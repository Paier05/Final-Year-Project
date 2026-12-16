"""Issue #20: tables and figures from the ft09 Fix C run, with #16's (no fix)
and #17's (Fix B) ft09 runs for comparison. No new play.

    python -m analysis.issue20_report     # results/issue20/report.json, results/issue20/figures/

Inputs: runs/ft09-v6c (#20), runs/ft09-v5 (#17), runs/ft09-v4 (#16), as
copied back from TC1; results/issue20/replay/ (the offline replay test).

Figures (results/issue20/figures/):
- ft09_score_per_round.png   seeds 1-5 per version, mean +- spread, gate
                             decision; #16's and #17's means per round
- ft09_clear_rate.png        clears per round, #20 next to #17 and #16
- ft09_bar_level.png         the bar's fill before every action of the final
                             parent's five episodes, game overs marked (no
                             episode cleared, so there is no clear block)
- ft09_episode_ends.png      how each episode ended, per round, three runs
- ft09_seed_scores.png, ft09_cost.png, ft09_lineage.png,
  ft09_frame_evidence.png, ft09_click_map.png, ft09_replay.png
                             #16's figures, for this run (click map: v0 and
                             the final parent)
- replay_counts.png          the offline replay test (analysis/issue20_figures.py)

Text (report.json): per-round rows, edits and drops by check, failures, the
three runs' comparison, how episodes ended, and what the Meta LLM wrote each
round about the bar / game over / restarts and about the notes vs the
measured evidence, with the fact-check labels of its accepted claims.
Colours: runs keep the replay figure's slots (#16 blue, #17 orange, #20
green) where runs are the series; in the score figure this run's versions
keep the decision colours of #16's figures, so #16 and #17 are grey there,
told apart by marker and line.
"""

from __future__ import annotations

import json
import os
import re
from collections import Counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

from analysis import issue16_report as report16  # noqa: E402
from analysis import issue17_report as report17  # noqa: E402
from analysis.evolution import DECISION_STYLE, _save  # noqa: E402
from analysis.figures import ROUND_COLOUR, SLOT3, SURFACE, TEXT_PRIMARY, TEXT_SECONDARY, _style  # noqa: E402
from analysis.issue20_replay import sentences  # noqa: E402  (every sentence; #17's keeps only bar / game-over ones)
from evolve import clear_block  # noqa: E402
from evolve.action_loop import load_frames, read_records  # noqa: E402

GAME = "ft09"
OUT_DIR = "results/issue20"
FIG_DIR = f"{OUT_DIR}/figures"
ROOTS = {"#16": "runs/ft09-v4", "#17": "runs/ft09-v5", "#20": "runs/ft09-v6c"}
RUN_COLOUR = {"#16": ROUND_COLOUR[0], "#17": ROUND_COLOUR[1], "#20": SLOT3}
RUN_NAME = {"#16": "#16 (no fix)", "#17": "#17 (Fix B)", "#20": "#20 (Fix B + Fix C)"}
OVERLAY = {"#16": dict(marker="D", linestyle="-"), "#17": dict(marker="s", linestyle=(0, (4, 2)))}
NOTES = re.compile(r"\b(notes?|measured|evidence|frame evidence)\b", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------


def meta_sentences(root: str, archive: dict[str, Any], pattern: re.Pattern) -> list[dict[str, Any]]:
    """Per round: the Meta LLM's sentences (analysis, edits' content and
    rationale) that match `pattern`, every attempt, with the edit's fate."""
    rows = []
    for record in archive["rounds"]:
        if record["round"] == 0:
            continue
        found = []
        for attempt in report16._attempts(root, record["round"]):
            meta = attempt.get("meta") or {}
            passed = {p["edit"].get("name") or p["edit"].get("index") for p in attempt.get("passed") or []
                      if p.get("source") == "meta"}
            for sentence in sentences(meta.get("analysis") or ""):
                if pattern.search(sentence):
                    found.append({"attempt": attempt["attempt"], "where": "analysis", "sentence": sentence[:400]})
            for edit in meta.get("edits") or []:
                name = edit.get("name") or edit.get("index")
                where = f"{edit.get('op')} {edit.get('target')} {name}"
                fate = "kept" if name in passed else "dropped"
                for part in ("content", "rationale"):
                    for sentence in sentences(str(edit.get(part) or "")):
                        if pattern.search(sentence):
                            found.append({"attempt": attempt["attempt"], "where": f"{where} ({part}, {fate})",
                                          "sentence": sentence[:400]})
        rows.append({"round": record["round"], "child": record.get("child"), "decision": record.get("decision"),
                     "sentences": found})
    return rows


def checked_claims(archive: dict[str, Any]) -> list[dict[str, Any]]:
    """The fact-check labels of every claim checked in each round (a
    version's record holds its round's dropped edits too: `kept` tells)."""
    out = []
    for entry in archive["versions"]:
        kept = {x["what"] for x in entry.get("edits_accepted") or []}
        claims = (entry.get("factcheck") or {}).get("claims") or []
        for claim in claims:
            out.append({"version": entry["version"], "decision": (entry.get("gate") or {}).get("decision"),
                        "kept": claim.get("what") in kept,
                        **{k: claim.get(k) for k in ("what", "quote", "kind", "label", "evidence")}})
    return out


def bar_episodes(root: str, archive: dict[str, Any], version: str) -> dict[str, Any]:
    """The bar (found as Analyze finds it, over the whole run) and its fill
    before every action of each episode of `version`, with the game overs.
    For the figure only: the Meta LLM never sees this."""
    episodes = report17._episodes(root, archive)
    bars = clear_block.bar_regions(episodes)
    out = []
    for episode in [e for e in episodes if e["version"] == version]:
        frames = load_frames(episode["frames"])
        first = np.asarray(frames[0])
        actions = clear_block._actions(episode["records"])
        series = []
        for r0, c0, r1, c1 in bars:
            start = first[r0:r1 + 1, c0:c1 + 1]
            points = [[int(a["action_index"]), int((np.asarray(frames[a["frame_before"]])[r0:r1 + 1, c0:c1 + 1]
                                                    != start).sum())]
                      for a in actions if np.asarray(frames[a["frame_before"]]).shape == first.shape]
            series.append({"rows": [r0, r1], "cols": [c0, c1], "total": int(start.size), "points": points})
        game_overs = [int(a["action_index"]) for a in actions if a.get("state") == "GAME_OVER"]
        resets = [int(a["action_index"]) for a in actions if a["action"] == "RESET"]
        out.append({"seed": episode["seed"], "series": series, "game_overs": game_overs, "resets": resets,
                    "steps": len(actions)})
    return {"version": version, "bars": [list(b) for b in bars], "episodes": sorted(out, key=lambda e: e["seed"])}


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------


def figure_score(rows: dict[str, list[dict[str, Any]]], archive: dict[str, Any]) -> str:
    mine = rows["#20"]
    figure, axes = plt.subplots(figsize=(9.2, 4.9), facecolor=SURFACE)
    _style(axes, grid_axis="y")
    by_version = {r["version"]: r for r in mine}
    xs, ys = zip(*[(r["round"], by_version[r["parent_after"]]["score_mean"]) for r in archive["rounds"]])
    axes.step(xs, ys, where="post", color=TEXT_SECONDARY, linewidth=1.2, linestyle=(0, (1, 2)), zorder=2)
    for run in ("#16", "#17"):
        shown = [r for r in rows[run] if r["round"] <= max(r["round"] for r in mine)]
        # Grey, told apart by marker and line: blue / orange / green already
        # mean accepted / rejected / baseline for this run's versions.
        axes.plot([r["round"] for r in shown], [r["score_mean"] for r in shown], color=TEXT_SECONDARY, linewidth=1.2,
                  markersize=5, markerfacecolor=SURFACE, zorder=3, **OVERLAY[run])
        axes.annotate(run, (shown[-1]["round"], shown[-1]["score_mean"]), textcoords="offset points", xytext=(-6, 7),
                      ha="right", fontsize=7.5, color=TEXT_SECONDARY)
        for row in shown:
            if row["clears"]:
                axes.annotate(f"{row['clears']} clear", (row["round"], row["score_mean"]), textcoords="offset points",
                              xytext=(-8, 6), ha="right", fontsize=7, color=TEXT_SECONDARY)
    for row in mine:
        style = DECISION_STYLE[row["decision"]]
        scores = [row["scores"][s] for s in sorted(row["scores"])]
        axes.scatter(row["round"] + np.linspace(-0.16, 0.16, len(scores)), scores, s=22, color=style["colour"],
                     alpha=0.4, edgecolors="none", zorder=4)
        axes.errorbar(row["round"], row["score_mean"], yerr=row["score_std"], color=style["colour"], capsize=4,
                      linewidth=1.2, zorder=5)
        axes.scatter([row["round"]], [row["score_mean"]], s=110, marker=style["marker"], color=style["colour"],
                     edgecolors=SURFACE, linewidths=2, zorder=6)
        axes.annotate(f"{row['version']} {row['score_mean']:.2f}\n{row['clears']}/{row['n']} clear",
                      (row["round"], row["score_mean"]), textcoords="offset points", xytext=(10, -4), fontsize=7.5,
                      color=TEXT_PRIMARY, va="top")
    axes.set_xticks([r["round"] for r in mine])
    axes.set_xticklabels([f"round {r['round']}" for r in mine], fontsize=8)
    axes.set_ylim(-0.04, 1.12)
    axes.set_xlim(-0.4, max(r["round"] for r in mine) + 0.8)
    axes.set_ylabel("goal-progress score (1 = Level 1 cleared)", fontsize=9, color=TEXT_PRIMARY)
    axes.set_title(f"{GAME} (#20, Fix B + Fix C): score per round, seeds 1-5 (dots), mean +- spread (large marks)",
                   fontsize=11, color=TEXT_PRIMARY, loc="left")
    handles = [Line2D([], [], marker=s["marker"], linestyle="none", color=s["colour"], markersize=8, label=s["label"])
               for s in DECISION_STYLE.values()]
    handles.append(Line2D([], [], color=TEXT_SECONDARY, linestyle=(0, (1, 2)), label="parent's mean (score to beat)"))
    for run in ("#16", "#17"):
        handles.append(Line2D([], [], color=TEXT_SECONDARY, markerfacecolor=SURFACE, label=f"{RUN_NAME[run]}, mean",
                              **OVERLAY[run]))
    axes.legend(handles=handles, frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=3)
    return _save(figure, FIG_DIR, f"{GAME}_score_per_round.png")


def figure_clear_rate(rows: dict[str, list[dict[str, Any]]]) -> str:
    rounds = [r["round"] for r in rows["#20"]]
    figure, axes = plt.subplots(figsize=(9.2, 3.8), facecolor=SURFACE)
    _style(axes, grid_axis="y")
    width = 0.26
    for offset, run in zip((-width, 0.0, width), ("#16", "#17", "#20")):
        data = {r["round"]: r for r in rows[run]}
        values = [data[r]["clears"] if r in data else 0 for r in rounds]
        bars = axes.bar(np.array(rounds) + offset, values, width, color=RUN_COLOUR[run], edgecolor=SURFACE,
                        linewidth=2, zorder=3, label=RUN_NAME[run])
        for bar, r, value in zip(bars, rounds, values):
            axes.annotate(f"{value}/{data[r]['n']}" if r in data else "-", (bar.get_x() + bar.get_width() / 2, value),
                          textcoords="offset points", xytext=(0, 2), ha="center", fontsize=7.5, color=TEXT_PRIMARY)
    axes.set_xticks(rounds)
    axes.set_xticklabels([f"round {r}" for r in rounds], fontsize=8)
    axes.set_ylim(0, 5.4)
    axes.set_ylabel("episodes that cleared Level 1 (of 5)", fontsize=9, color=TEXT_PRIMARY)
    axes.set_title(f"{GAME}: clear rate per round, same loop and seeds", fontsize=11, color=TEXT_PRIMARY, loc="left")
    axes.legend(frameon=False, fontsize=8.5, loc="upper left")
    return _save(figure, FIG_DIR, f"{GAME}_clear_rate.png")


def figure_bar_level(data: dict[str, Any]) -> str:
    episodes = data["episodes"]
    figure, grid = plt.subplots(len(episodes), 1, figsize=(9.2, 1.55 * len(episodes) + 1.0), facecolor=SURFACE,
                                squeeze=False, sharex=True)
    for axes, item in zip(grid[:, 0], episodes):
        _style(axes, grid_axis="y")
        for series in item["series"]:
            xs, ys = zip(*series["points"]) if series["points"] else ((), ())
            axes.step(xs, [100 * y / series["total"] for y in ys], where="post", color=ROUND_COLOUR[0], linewidth=1.4)
        for step in item["game_overs"]:
            axes.axvline(step, color=ROUND_COLOUR[1], linewidth=1.1, linestyle=(0, (4, 3)))
        for step in item["resets"]:
            axes.axvline(step, color=TEXT_SECONDARY, linewidth=1.1, linestyle=(0, (1, 2)))
        axes.set_ylim(0, 108)
        axes.set_yticks([0, 50, 100])
        axes.text(0.005, 0.93, f"seed {item['seed']}: {len(item['game_overs'])} game over(s)"
                  + (f", {len(item['resets'])} RESET(s) by the player" if item["resets"] else ""),
                  transform=axes.transAxes, fontsize=8, color=TEXT_PRIMARY, va="top")
    grid[len(episodes) // 2, 0].set_ylabel("bar filled (%)", fontsize=8.5, color=TEXT_PRIMARY)
    grid[-1, 0].set_xlabel("step (actions taken)", fontsize=8.5, color=TEXT_PRIMARY)
    handles = [Line2D([], [], color=ROUND_COLOUR[0], linewidth=1.4, label="bar fill before each action"),
               Line2D([], [], color=ROUND_COLOUR[1], linestyle=(0, (4, 3)), label="game over, then restart"),
               Line2D([], [], color=TEXT_SECONDARY, linestyle=(0, (1, 2)), label="RESET by the player")]
    figure.legend(handles=handles, frameon=False, fontsize=8, ncol=3, loc="lower center", bbox_to_anchor=(0.5, 0.0))
    bar = data["bars"][0] if data["bars"] else None
    where = f"rows {bar[0]}-{bar[2]}, cols {bar[1]}-{bar[3]}" if bar else "not found"
    figure.suptitle(f"{GAME}: the bar ({where}) over the final parent {data['version']}'s episodes; no episode "
                    f"cleared (measured from the frames)", fontsize=10.5, color=TEXT_PRIMARY, x=0.01, ha="left")
    figure.tight_layout(rect=(0, 0.05, 1, 0.96))
    return _save(figure, FIG_DIR, f"{GAME}_bar_level.png")


def figure_episode_ends(ends: dict[str, dict[int, Counter]]) -> str:
    rounds = sorted(ends["#20"])
    figure, axes = plt.subplots(figsize=(9.2, 4.2), facecolor=SURFACE)
    _style(axes, grid_axis="y")
    width = 0.26
    seen = set()
    for offset, run in zip((-width, 0.0, width), ("#16", "#17", "#20")):
        bottom = np.zeros(len(rounds))
        for reason, (label, colour) in report17.END_STYLE.items():
            counts = np.array([ends[run].get(r, Counter())[reason] for r in rounds], dtype=float)
            if not counts.any():
                continue
            seen.add(reason)
            axes.bar(np.array(rounds) + offset, counts, width, bottom=bottom, color=colour, edgecolor=SURFACE,
                     linewidth=1.5, alpha=1.0 if run == "#20" else 0.45, zorder=3)
            bottom += counts
        for r, total in zip(rounds, bottom):
            axes.text(r + offset, total + 0.1, run, ha="center", fontsize=7, color=TEXT_PRIMARY)
    axes.set_xticks(rounds)
    axes.set_xticklabels([f"round {r}" for r in rounds], fontsize=8)
    axes.set_ylim(0, 6)
    axes.set_ylabel("episodes (of 5)", fontsize=9, color=TEXT_PRIMARY)
    axes.set_title(f"{GAME}: how each episode ended, #20 (solid) next to #16 and #17 (faded)", fontsize=11,
                   color=TEXT_PRIMARY, loc="left")
    handles = [Line2D([], [], marker="s", linestyle="none", color=colour, markersize=9, label=label)
               for reason, (label, colour) in report17.END_STYLE.items() if reason in seen]
    axes.legend(handles=handles, frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=4)
    return _save(figure, FIG_DIR, f"{GAME}_episode_ends.png")


# ---------------------------------------------------------------------------


def main() -> int:
    report16.FIG_DIR = FIG_DIR   # #16's figure functions save to this module-level directory
    root = ROOTS["#20"]
    archives = {run: report16.load_archive(path) for run, path in ROOTS.items()}
    rows = {run: report16.round_rows(a) for run, a in archives.items()}
    edits = {run: report16.edit_rows(ROOTS[run], a) for run, a in archives.items()}
    archive = archives["#20"]
    state = json.load(open(os.path.join(root, "run_state.json"), encoding="utf-8"))
    parent = report16.final_parent(archive)
    bars = bar_episodes(root, archive, parent)
    ends = {run: report17.end_reasons(a) for run, a in archives.items()}
    figures = [
        figure_score(rows, archive),
        figure_clear_rate(rows),
        figure_bar_level(bars),
        figure_episode_ends(ends),
        report16.figure_seed_scores(GAME, rows["#20"], archive),
        report16.figure_cost(GAME, rows["#20"], archive, []),
        report16.figure_lineage(GAME, rows["#20"], edits["#20"]),
        report16.figure_frame_evidence(GAME, root, archive),
    ]
    click_map, click_stats = report16.figure_click_map(GAME, root, archive)
    replay, replay_info = report16.figure_replay(GAME, root, archive)
    figures += [click_map, replay, f"{FIG_DIR}/replay_counts.png"]
    with open(f"{OUT_DIR}/replay/review.json", encoding="utf-8") as handle:
        review = json.load(handle)
    report = {
        "run": root, "status": state["status"], "round": state["round"], "stage": state["stage"],
        "parent": parent, "models": state.get("models"),
        "paths": {"archive": f"{root}/archive.json", "rejected_edits": f"{root}/rejected_edits.jsonl",
                  "trajectories": f"{root}/trajectories/", "frames": f"{root}/frames/",
                  "final_harness": f"{root}/harnesses/{parent}/", "changelog": f"{root}/CHANGELOG.md",
                  "meta_inputs_and_outputs": f"{root}/reports/round_<n>/", "figures": f"{FIG_DIR}/",
                  "replay_test": f"{OUT_DIR}/replay/"},
        "rounds": rows["#20"], "edits": edits["#20"], "checks": report16.check_rows(archive),
        "failures": report16.failure_rows(root, archive),
        "bar_level": {"version": bars["version"], "bars": bars["bars"],
                      "game_overs": {e["seed"]: e["game_overs"] for e in bars["episodes"]},
                      "resets_by_player": {e["seed"]: e["resets"] for e in bars["episodes"]}},
        "clear_blocks": [],
        "meta_on_bar_and_game_over": meta_sentences(root, archive, report17.TOPIC),
        "meta_on_notes_and_evidence": meta_sentences(root, archive, NOTES),
        "checked_claims": checked_claims(archive),
        "comparison": {run: report16.comparison(rows[run], archives[run], edits[run], None) for run in ROOTS},
        "rounds_by_run": {run: [{k: r[k] for k in ("round", "version", "score_mean", "clears", "cost_mean",
                                                   "decision")} for r in rows[run]] for run in ROOTS},
        "episode_ends": {run: {r: dict(c) for r, c in e.items()} for run, e in ends.items()},
        "replay_test": {"review": review["rows"]},
        "click_map": click_stats, "replay": replay_info,
        "figures": [f.replace(os.sep, "/") for f in figures if f],
    }
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, "report.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, indent=1, ensure_ascii=False)
    for path in report["figures"]:
        print("wrote", path)
    print(f"final parent {parent}; game overs per seed in {parent}: "
          f"{ {e['seed']: len(e['game_overs']) for e in bars['episodes']} }")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
