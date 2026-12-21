"""Graphs of the #18 final check: v0, best@r5 and best@r10 on new seeds 6-10.

    python scripts/plot_final_check.py
    python scripts/plot_final_check.py --results runs/final_check_v6/results.jsonl --out figures/final_check_v6

Reads only the saved results (one line per episode, written by
evolve/final_check.py) and each game's archive.json (for each version's mean
score on seeds 1-5 in the run), so it can be rerun at any time. Run it on the
machine running the agent, after copying the results back; never on the
cluster head node.

Writes to --out:
    final_check_score.png       per game: mean score on seeds 6-10 per version,
                                each seed a dot, a min-max line
    final_check_efficiency.png  per game: clear rate (top), player tokens per
                                clear (bottom); "no clear" where there is none
    seen_vs_unseen.png          per game: each version's mean score on seeds
                                1-5 (run) -> on seeds 6-10 (final check)
    final_check.csv             the numbers behind the three graphs

Definitions (as evolve/measures.py): tokens per clear = all player tokens of
a version's episodes / its clears (failed episodes count); tokens and actions
per cleared episode = medians over the cleared episodes; tokens per episode =
median over all episodes.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import statistics
import sys
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402

GAME_ORDER = ("ls20", "ft09", "vc33")
LABEL_ORDER = ("v0", "best@r5", "best@r10")
# One colour per version label in every graph: the reference palette's first
# three categorical slots, which pass the colour-blind checks for all pairs
# (dataviz validate_palette.js, light surface). Aqua is under 3:1 contrast, so
# every bar carries a visible value label and the CSV is the table view.
COLOURS = {"v0": "#2a78d6", "best@r5": "#eb6834", "best@r10": "#1baf7a"}
INK, INK_2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"
CSV_FIELDS = ("game", "version_label", "version_id", "same_as", "n_episodes", "seeds", "score_mean", "score_min",
              "score_max", "n_clears", "clear_rate", "tokens_per_clear", "tokens_per_cleared_episode",
              "actions_per_cleared_episode", "tokens_per_episode", "player_tokens_total",
              "score_mean_seeds_1_5")


def read_results(path: str) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def seen_scores(archive_path: str) -> dict[str, float]:
    """Each version's mean score on the run's seeds (1-5), from archive.json."""
    if not os.path.exists(archive_path):
        return {}
    with open(archive_path, encoding="utf-8") as handle:
        archive = json.load(handle)
    return {v["version"]: v["score_mean"] for v in archive.get("versions") or []}


def _ordered(values: list[str], order: tuple[str, ...]) -> list[str]:
    return [v for v in order if v in values] + sorted(v for v in values if v not in order)


def summarise(lines: list[dict[str, Any]], seen: dict[str, dict[str, float]]) -> list[dict[str, Any]]:
    """One row per (game, version label), in game and label order."""
    rows = []
    for game in _ordered(sorted({line["game"] for line in lines}), GAME_ORDER):
        mine = [line for line in lines if line["game"] == game]
        for label in _ordered(sorted({line["version_label"] for line in mine}), LABEL_ORDER):
            eps = sorted((line for line in mine if line["version_label"] == label), key=lambda line: line["seed"])
            scores = [float(e["score"]) for e in eps]
            tokens = [int(e["player_tokens"]) for e in eps]
            clears = [e for e in eps if e["cleared"]]
            version = eps[0]["version_id"]
            rows.append({
                "game": game, "version_label": label, "version_id": version, "same_as": eps[0].get("same_as") or "",
                "n_episodes": len(eps), "seeds": " ".join(str(e["seed"]) for e in eps),
                "score_mean": round(statistics.fmean(scores), 4), "score_min": min(scores), "score_max": max(scores),
                "n_clears": len(clears), "clear_rate": round(len(clears) / len(eps), 4),
                "tokens_per_clear": round(sum(tokens) / len(clears)) if clears else None,
                "tokens_per_cleared_episode": statistics.median([int(e["player_tokens"]) for e in clears]) if clears else None,
                "actions_per_cleared_episode": statistics.median([int(e["steps_to_clear"] or e["actions"])
                                                                  for e in clears]) if clears else None,
                "tokens_per_episode": statistics.median(tokens),
                "player_tokens_total": sum(tokens),
                "score_mean_seeds_1_5": (seen.get(game) or {}).get(version),
                "_scores": scores,
            })
    return rows


def write_csv(rows: list[dict[str, Any]], path: str) -> None:
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: "" if row[k] is None else row[k] for k in CSV_FIELDS})


def _tick(row: dict[str, Any]) -> str:
    same = f"\n= {row['same_as']}" if row["same_as"] else ""
    return f"{row['version_label']}\n({row['version_id']}){same}"


def _style(ax: Any) -> None:
    ax.set_facecolor(SURFACE)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(INK_2)
    ax.tick_params(colors=INK_2, labelsize=8)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _figure(rows_by_game: dict[str, list[dict[str, Any]]], nrows: int, title: str) -> tuple[Any, Any]:
    games = list(rows_by_game)
    fig, axes = plt.subplots(nrows, len(games), figsize=(4.2 * len(games), 3.6 * nrows), squeeze=False)
    fig.patch.set_facecolor(SURFACE)
    fig.suptitle(title, color=INK, fontsize=12, fontweight="bold")
    return fig, axes


def _by_game(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        out.setdefault(row["game"], []).append(row)
    return out


def plot_score(rows: list[dict[str, Any]], path: str) -> None:
    groups = _by_game(rows)
    fig, axes = _figure(groups, 1, "Final check: goal-progress score on new seeds 6–10")
    for ax, (game, items) in zip(axes[0], groups.items()):
        _style(ax)
        for x, row in enumerate(items):
            colour = COLOURS.get(row["version_label"], INK_2)
            ax.bar(x, row["score_mean"], width=0.55, color=colour, alpha=0.85, edgecolor=SURFACE, linewidth=2)
            ax.vlines(x, row["score_min"], row["score_max"], color=INK, linewidth=1.5)
            jitter = [(-0.12 + 0.24 * i / max(1, len(row["_scores"]) - 1)) for i in range(len(row["_scores"]))]
            ax.scatter([x + j for j in jitter], row["_scores"], s=22, color=INK, edgecolor=SURFACE, linewidth=0.8,
                       zorder=3)
            ax.text(x, min(1.0, row["score_max"]) + 0.03, f"{row['score_mean']:.2f}", ha="center", va="bottom",
                    color=INK, fontsize=8)
        ax.set_xticks(range(len(items)), [_tick(r) for r in items])
        ax.set_ylim(0, 1.12)
        ax.set_title(game, color=INK, fontsize=10)
        ax.set_ylabel("mean score, seeds 6–10 (0–1)", color=INK_2, fontsize=8)
    fig.text(0.5, 0.005, "bar = mean of 5 seeds · dots = each seed · line = min–max", ha="center",
             color=INK_2, fontsize=7)
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    fig.savefig(path, dpi=150, facecolor=SURFACE)
    plt.close(fig)


def plot_efficiency(rows: list[dict[str, Any]], path: str) -> None:
    groups = _by_game(rows)
    fig, axes = _figure(groups, 2, "Final check: clear rate and player tokens per clear on seeds 6–10")
    for col, (game, items) in enumerate(groups.items()):
        top, bottom = axes[0][col], axes[1][col]
        for ax in (top, bottom):
            _style(ax)
        peak = max([r["tokens_per_clear"] or 0 for r in items] + [1])
        for x, row in enumerate(items):
            colour = COLOURS.get(row["version_label"], INK_2)
            rate = 100 * row["clear_rate"]
            top.bar(x, rate, width=0.55, color=colour, alpha=0.85, edgecolor=SURFACE, linewidth=2)
            top.text(x, rate + 2, f"{rate:.0f}% ({row['n_clears']}/{row['n_episodes']})", ha="center", va="bottom",
                     color=INK, fontsize=8)
            if row["tokens_per_clear"] is None:
                bottom.text(x, peak * 0.03, "no clear", ha="center", va="bottom", color=INK_2, fontsize=8,
                            style="italic")
            else:
                bottom.bar(x, row["tokens_per_clear"], width=0.55, color=colour, alpha=0.85, edgecolor=SURFACE,
                           linewidth=2)
                bottom.text(x, row["tokens_per_clear"] + peak * 0.02, f"{row['tokens_per_clear']:,}", ha="center",
                            va="bottom", color=INK, fontsize=8)
        for ax in (top, bottom):
            ax.set_xticks(range(len(items)), [_tick(r) for r in items])
            ax.set_xlim(-0.6, len(items) - 0.4)  # room for a "no clear" slot with no bar
        top.set_ylim(0, 115)
        top.set_title(game, color=INK, fontsize=10)
        top.set_ylabel("clear rate (%)", color=INK_2, fontsize=8)
        bottom.set_ylim(0, peak * 1.18)
        bottom.set_ylabel("player tokens per clear (tokens)", color=INK_2, fontsize=8)
        bottom.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(
            lambda v, _p: f"{v / 1e6:.1f}M" if v >= 1e6 else f"{v / 1e3:.0f}k" if v else "0"))
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(path, dpi=150, facecolor=SURFACE)
    plt.close(fig)


def plot_seen_vs_unseen(rows: list[dict[str, Any]], path: str) -> None:
    groups = _by_game(rows)
    fig, axes = _figure(groups, 1, "Seen vs new seeds: mean score on seeds 1–5 (run) and 6–10 (final check)")
    for ax, (game, items) in zip(axes[0], groups.items()):
        _style(ax)
        missing = []
        ends: dict[float, list[str]] = {}
        for row in items:
            colour = COLOURS.get(row["version_label"], INK_2)
            name = f"{row['version_label']} ({row['version_id']})" + (f" = {row['same_as']}" if row["same_as"] else "")
            if row["score_mean_seeds_1_5"] is None:
                missing.append(name)
                continue
            ys = [row["score_mean_seeds_1_5"], row["score_mean"]]
            ax.plot([0, 1], ys, color=colour, linewidth=2, linestyle="--" if row["same_as"] else "-",
                    marker="o", markersize=8, markeredgecolor=SURFACE, markeredgewidth=1.5, label=name)
            ends.setdefault(round(ys[1], 2), []).append(row["version_label"])
        # One end label per value (versions that end level share it), nudged
        # apart so that close values do not overlap.
        placed: list[float] = []
        for value in sorted(ends):
            y = max([value] + [p + 0.06 for p in placed])
            placed.append(y)
            ax.text(1.06, y, f"{', '.join(ends[value])} {value:.2f}", va="center", color=INK, fontsize=8)
        ax.set_xticks([0, 1], ["seeds 1–5\n(run)", "seeds 6–10\n(final check)"])
        ax.set_xlim(-0.25, 1.55)
        ax.set_ylim(0, 1.05)
        ax.set_title(game, color=INK, fontsize=10)
        ax.set_ylabel("mean score (0–1)", color=INK_2, fontsize=8)
        ax.legend(loc="lower left", fontsize=7, frameon=False, labelcolor=INK)
        if missing:
            ax.text(0.5, 0.02, "no seeds 1–5 score for " + ", ".join(missing), transform=ax.transAxes,
                    ha="center", color=INK_2, fontsize=7)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(path, dpi=150, facecolor=SURFACE)
    plt.close(fig)


def main(argv: list[str] | None = None) -> dict[str, str]:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--results", default=os.path.join("runs", "final_check_v6", "results.jsonl"))
    parser.add_argument("--archive", action="append", default=[], metavar="GAME=PATH",
                        help="a game's archive.json (default runs/<game>-v6/archive.json)")
    parser.add_argument("--out", default=os.path.join("figures", "final_check_v6"))
    args = parser.parse_args(argv)
    lines = read_results(args.results)
    given = dict(item.split("=", 1) for item in args.archive)
    games = sorted({line["game"] for line in lines})
    seen = {g: seen_scores(given.get(g) or os.path.join("runs", f"{g}-v6", "archive.json")) for g in games}
    rows = summarise(lines, seen)
    os.makedirs(args.out, exist_ok=True)
    out = {name: os.path.join(args.out, name) for name in
           ("final_check_score.png", "final_check_efficiency.png", "seen_vs_unseen.png", "final_check.csv")}
    write_csv(rows, out["final_check.csv"])
    plot_score(rows, out["final_check_score.png"])
    plot_efficiency(rows, out["final_check_efficiency.png"])
    plot_seen_vs_unseen(rows, out["seen_vs_unseen.png"])
    for path in out.values():
        print("wrote", path)
    return out


if __name__ == "__main__":
    main(sys.argv[1:])
