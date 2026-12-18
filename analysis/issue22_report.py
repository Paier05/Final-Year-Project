"""Issue #22: tables and figures from the two ft09 Fix D runs, with #16's (no
fix), #17's (Fix B) and #20's (Fix B + C) ft09 runs for comparison. No new play.

    python -m analysis.issue22_report     # results/issue22/report.json, results/issue22/figures/

Inputs: runs/ft09-v7d (Run A, from v0), runs/ft09-v7d-from16v4 (Run B, from
#16's v4), runs/ft09-v6c (#20), runs/ft09-v5 (#17), runs/ft09-v4 (#16), as
copied back from TC1; logs/ (the jobs' output); results/issue22/replay/ (the
offline replay test) and results/issue22/gap/ (analysis/issue22_gap.py).

Figures (results/issue22/figures/):
- ft09_score_per_round.png  Run A and Run B (one panel each): seeds 1-5 per
                            version, mean +- spread, gate decision; #16's,
                            #17's and #20's means per round in grey
- ft09_clear_rate.png       clears per round, the five runs side by side
- ft09_game_overs.png       game overs per episode, per round, both runs,
                            with the three earlier runs' means in grey
- ft09_region_fill_run_<a|b>.png  the row-63 region's fill before every
                            action of the final parent's episodes, game
                            overs and the clear marked (measured from frames)
- run_<a|b>/ft09-run<A|B>_{lineage,click_map,replay,seed_scores}.png
                            #16's figures, per run (click map: v0 and the
                            final parent; replay: the final parent's
                            shortest clear)
- replay_counts.png         the offline replay test, input x condition,
                            from the hand review (review.json)

Text (report.json): per-round rows with per-seed scores, every clear's
block, edits and drops by check, the fact-check labels of every checked
claim, every claims-review decision with its fact and where the claim came
from, whether a bar-goal line was in each round's parent, reviewed, and
left in the child, how episodes ended, failed model calls per job, and the
five runs' comparison.

Colours: runs keep #20's slots (#16 blue, #17 orange, #20 aqua) and take the
next two for #22 (Run A yellow, Run B magenta); checked with the dataviz
validator on the light surface (all checks pass; aqua, yellow and magenta
are below 3:1, so every bar carries its value). In the score figure the
runs' own versions keep the decision colours of #16's figures, so the
earlier runs are grey there, told apart by marker and line.
"""

from __future__ import annotations

import glob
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
from analysis import issue22_gap as gap  # noqa: E402
from analysis.evolution import DECISION_STYLE, _save  # noqa: E402
from analysis.figures import ROUND_COLOUR, SLOT3, SURFACE, TEXT_PRIMARY, TEXT_SECONDARY, _style  # noqa: E402
from analysis.issue20_replay import BAR, GOAL, load_cfg, sentences  # noqa: E402
from analysis.issue20_report import bar_episodes, checked_claims  # noqa: E402
from evolve import clear_block, fix_d  # noqa: E402
from evolve.harness import load_harness  # noqa: E402

GAME = "ft09"
OUT_DIR = "results/issue22"
FIG_DIR = f"{OUT_DIR}/figures"
SLOT4, SLOT5 = "#eda100", "#e87ba4"
ROOTS = {"#16": "runs/ft09-v4", "#17": "runs/ft09-v5", "#20": "runs/ft09-v6c",
         "A": "runs/ft09-v7d", "B": "runs/ft09-v7d-from16v4"}
MINE = ("A", "B")
EARLIER = ("#16", "#17", "#20")
RUN_COLOUR = {"#16": ROUND_COLOUR[0], "#17": ROUND_COLOUR[1], "#20": SLOT3, "A": SLOT4, "B": SLOT5}
RUN_NAME = {"#16": "#16 (no fix)", "#17": "#17 (Fix B)", "#20": "#20 (Fix B + C)",
            "A": "#22 Run A (B + C + D, from v0)", "B": "#22 Run B (B + C + D, from #16's v4)"}
OVERLAY = {"#16": dict(marker="D", linestyle="-"), "#17": dict(marker="s", linestyle=(0, (4, 2))),
           "#20": dict(marker="^", linestyle=(0, (1, 1.5)))}
LOGS = {"A": "logs/output_evo-ft09-v7d_*.out", "B": "logs/output_evo-ft09-v7d-b_*.out"}
# "The level clears when the bar reaches 18/64" names a win without #20's goal words.
GOAL22 = re.compile(GOAL.pattern + r"|\blevel\s+(clears|completes)\b", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------


def game_overs(root: str, archive: dict[str, Any]) -> dict[int, list[int]]:
    """Game overs per episode (actions whose state is GAME_OVER), per round."""
    out: dict[int, list[int]] = {}
    for episode in report17._episodes(root, archive):
        count = sum(1 for a in clear_block._actions(episode["records"]) if a.get("state") == "GAME_OVER")
        out.setdefault(episode["round"], []).append(count)
    return dict(sorted(out.items()))


def _goal_lines(harness: Any) -> list[str]:
    return [s for t in fix_d.texts(harness) for s in sentences(t) if GOAL22.search(s) and BAR.search(s)]


def bar_goal_rows(root: str, archive: dict[str, Any]) -> list[dict[str, Any]]:
    """Per round: the bar-goal lines in the parent, the claims-review items
    about the bar, and the bar-goal lines in the child (if one was written)."""
    harnesses = os.path.join(root, "harnesses")
    rows = []
    for record in archive["rounds"]:
        if record["round"] == 0:
            continue
        reviewed = []
        for attempt in report16._attempts(root, record["round"]):
            for call in (attempt.get("fix_d") or {}).get("calls", []):
                for item in call.get("items") or []:
                    if BAR.search(str(item.get("claim"))):
                        reviewed.append({"attempt": attempt["attempt"], "call": call.get("call"),
                                         **{k: item.get(k) for k in ("claim", "decision", "fact")}})
        child = record.get("child")
        rows.append({
            "round": record["round"], "parent": record["parent_before"], "child": child,
            "decision": record.get("decision"), "parent_after": record["parent_after"],
            "in_parent": _goal_lines(load_harness(record["parent_before"], harnesses)),
            "reviewed": reviewed,
            "in_child": _goal_lines(load_harness(child, harnesses)) if child else None,
        })
    return rows


def model_failures(run: str) -> list[dict[str, Any]]:
    out = []
    for path in sorted(glob.glob(LOGS[run])):
        text = open(path, encoding="utf-8", errors="replace").read()
        out.append({"log": path.replace(os.sep, "/"), "player_call_failures": text.count("model call failed"),
                    "http_524": text.count("model call failed: Server error 524")})
    return out


def clear_rows(root: str, archive: dict[str, Any]) -> dict[str, Any]:
    bars, blocks = report17.clears(root, archive)
    actions = {(v["version"], e["seed"]): e["actions_used"] for v in archive["versions"] for e in v["episodes"]}
    return {"bars": bars, "clears": [{k: b[k] for k in ("version", "round", "seed", "lines")}
                                     | {"actions": actions[(b["version"], b["seed"])]} for b in blocks]}


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------


def _score_panel(axes: plt.Axes, run: str, rows: dict[str, list[dict[str, Any]]], archive: dict[str, Any],
                 last_round: int) -> None:
    _style(axes, grid_axis="y")
    mine = rows[run]
    by_version = {r["version"]: r for r in mine}
    xs, ys = zip(*[(r["round"], by_version[r["parent_after"]]["score_mean"]) for r in archive["rounds"]])
    axes.step(list(xs) + [last_round + 0.5], list(ys) + [ys[-1]], where="post", color=TEXT_SECONDARY,
              linewidth=1.2, linestyle=(0, (1, 2)), zorder=2)
    for other in EARLIER:
        shown = [r for r in rows[other] if r["round"] <= last_round]
        axes.plot([r["round"] for r in shown], [r["score_mean"] for r in shown], color=TEXT_SECONDARY, linewidth=1.1,
                  markersize=5, markerfacecolor=SURFACE, alpha=0.8, zorder=3, **OVERLAY[other])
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
                      (row["round"], row["score_mean"]), textcoords="offset points", xytext=(9, -4), fontsize=7.5,
                      color=TEXT_PRIMARY, va="top")
    axes.set_xticks(range(last_round + 1))
    axes.set_xticklabels([f"round {r}" for r in range(last_round + 1)], fontsize=8)
    axes.set_ylim(-0.04, 1.14)
    axes.set_xlim(-0.4, last_round + 0.8)
    axes.set_title(RUN_NAME[run], fontsize=10, color=TEXT_PRIMARY, loc="left")


def figure_score(rows: dict[str, list[dict[str, Any]]], archives: dict[str, dict[str, Any]]) -> str:
    figure, grid = plt.subplots(1, 2, figsize=(12.4, 4.9), facecolor=SURFACE, sharey=True)
    last = max(r["round"] for run in MINE for r in archives[run]["rounds"])
    for axes, run in zip(grid, MINE):
        _score_panel(axes, run, rows, archives[run], last)
    grid[0].set_ylabel("goal-progress score (1 = Level 1 cleared)", fontsize=9, color=TEXT_PRIMARY)
    handles = [Line2D([], [], marker=s["marker"], linestyle="none", color=s["colour"], markersize=8, label=s["label"])
               for s in DECISION_STYLE.values()]
    handles.append(Line2D([], [], color=TEXT_SECONDARY, linestyle=(0, (1, 2)), label="parent's mean (score to beat)"))
    handles += [Line2D([], [], color=TEXT_SECONDARY, markerfacecolor=SURFACE, label=f"{RUN_NAME[r]}, mean",
                       **OVERLAY[r]) for r in EARLIER]
    figure.legend(handles=handles, frameon=False, fontsize=8, loc="lower center", ncol=4, bbox_to_anchor=(0.5, -0.04))
    figure.suptitle(f"{GAME} (#22, Fix B + C + D): score per round, seeds 1-5 (dots), mean +- spread (large marks)",
                    fontsize=11, color=TEXT_PRIMARY, x=0.01, ha="left")
    figure.tight_layout(rect=(0, 0.08, 1, 0.95))
    return _save(figure, FIG_DIR, f"{GAME}_score_per_round.png")


def figure_clear_rate(rows: dict[str, list[dict[str, Any]]]) -> str:
    rounds = list(range(max(r["round"] for run in ROOTS for r in rows[run]) + 1))
    figure, axes = plt.subplots(figsize=(11.2, 4.0), facecolor=SURFACE)
    _style(axes, grid_axis="y")
    width = 0.16
    for offset, run in zip(np.arange(-2, 3) * width, ROOTS):
        data = {r["round"]: r for r in rows[run]}
        values = [data[r]["clears"] if r in data else 0 for r in rounds]
        bars = axes.bar(np.array(rounds) + offset, values, width, color=RUN_COLOUR[run], edgecolor=SURFACE,
                        linewidth=2, zorder=3, label=RUN_NAME[run])
        for bar, r, value in zip(bars, rounds, values):
            axes.annotate(f"{value}" if r in data else "-", (bar.get_x() + bar.get_width() / 2, value),
                          textcoords="offset points", xytext=(0, 2), ha="center", fontsize=7.5, color=TEXT_PRIMARY)
    axes.set_xticks(rounds)
    axes.set_xticklabels([f"round {r}" for r in rounds], fontsize=8)
    axes.set_ylim(0, 5.4)
    axes.set_ylabel("episodes that cleared Level 1 (of 5)", fontsize=9, color=TEXT_PRIMARY)
    axes.set_title(f"{GAME}: clear rate per round, same loop and seeds (\"-\": no version that round)", fontsize=11,
                   color=TEXT_PRIMARY, loc="left")
    axes.legend(frameon=False, fontsize=8, loc="upper left")
    return _save(figure, FIG_DIR, f"{GAME}_clear_rate.png")


def figure_game_overs(overs: dict[str, dict[int, list[int]]]) -> str:
    figure, grid = plt.subplots(1, 2, figsize=(12.4, 4.2), facecolor=SURFACE, sharey=True)
    top = max(max(v) for run in ROOTS for v in overs[run].values())
    for axes, run in zip(grid, MINE):
        _style(axes, grid_axis="y")
        rounds = sorted(overs[run])
        for other in EARLIER:
            shown = sorted(overs[other])
            axes.plot(shown, [np.mean(overs[other][r]) for r in shown], color=TEXT_SECONDARY, linewidth=1.1,
                      markersize=5, markerfacecolor=SURFACE, alpha=0.8, zorder=2, **OVERLAY[other])
        for r in rounds:
            values = overs[run][r]
            axes.scatter(r + np.linspace(-0.16, 0.16, len(values)), values, s=24, color=RUN_COLOUR[run], alpha=0.55,
                         edgecolors="none", zorder=3)
            mean = float(np.mean(values))
            axes.scatter([r], [mean], s=90, marker="o", color=RUN_COLOUR[run], edgecolors=TEXT_PRIMARY,
                         linewidths=0.8, zorder=4)
            axes.annotate(f"{mean:.1f}", (r, mean), textcoords="offset points", xytext=(9, -3), fontsize=7.5,
                          color=TEXT_PRIMARY)
        axes.set_xticks(range(6))
        axes.set_xticklabels([f"round {r}" for r in range(6)], fontsize=8)
        axes.set_ylim(-0.4, top + 1)
        axes.set_title(RUN_NAME[run], fontsize=10, color=TEXT_PRIMARY, loc="left")
    grid[0].set_ylabel("game overs per episode", fontsize=9, color=TEXT_PRIMARY)
    handles = [Line2D([], [], marker="o", linestyle="none", color=TEXT_SECONDARY, alpha=0.55, markersize=5,
                      label="one episode (run colour)"),
               Line2D([], [], marker="o", linestyle="none", color=TEXT_SECONDARY, markeredgecolor=TEXT_PRIMARY,
                      markersize=8, label="mean of the 5 episodes")]
    handles += [Line2D([], [], color=TEXT_SECONDARY, markerfacecolor=SURFACE, label=f"{RUN_NAME[r]}, mean",
                       **OVERLAY[r]) for r in EARLIER]
    figure.legend(handles=handles, frameon=False, fontsize=8, loc="lower center", ncol=5, bbox_to_anchor=(0.5, -0.03))
    figure.suptitle(f"{GAME}: game overs per episode (the 32-click budget ran out), per round", fontsize=11,
                    color=TEXT_PRIMARY, x=0.01, ha="left")
    figure.tight_layout(rect=(0, 0.07, 1, 0.95))
    return _save(figure, FIG_DIR, f"{GAME}_game_overs.png")


def figure_region_fill(run: str, data: dict[str, Any], solved: dict[int, int | None]) -> str:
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
        cleared = solved.get(item["seed"])
        if cleared is not None:
            axes.axvline(cleared, color=SLOT3, linewidth=2.0)
        axes.set_ylim(0, 108)
        axes.set_yticks([0, 50, 100])
        axes.text(0.005, 0.93, f"seed {item['seed']}: {len(item['game_overs'])} game over(s)"
                  + (f", {len(item['resets'])} RESET(s) by the player" if item["resets"] else "")
                  + (f", cleared at action {cleared}" if cleared is not None else ", not cleared"),
                  transform=axes.transAxes, fontsize=8, color=TEXT_PRIMARY, va="top")
    grid[len(episodes) // 2, 0].set_ylabel("region filled (%)", fontsize=8.5, color=TEXT_PRIMARY)
    grid[-1, 0].set_xlabel("step (actions taken)", fontsize=8.5, color=TEXT_PRIMARY)
    handles = [Line2D([], [], color=ROUND_COLOUR[0], linewidth=1.4, label="fill before each action"),
               Line2D([], [], color=ROUND_COLOUR[1], linestyle=(0, (4, 3)), label="game over, then restart"),
               Line2D([], [], color=TEXT_SECONDARY, linestyle=(0, (1, 2)), label="RESET by the player"),
               Line2D([], [], color=SLOT3, linewidth=2.0, label="Level 1 cleared")]
    figure.legend(handles=handles, frameon=False, fontsize=8, ncol=4, loc="lower center", bbox_to_anchor=(0.5, 0.0))
    bar = data["bars"][0] if data["bars"] else None
    where = f"rows {bar[0]}-{bar[2]}, cols {bar[1]}-{bar[3]}" if bar else "not found"
    figure.suptitle(f"{GAME} {RUN_NAME[run]}: the region ({where}) over the final parent {data['version']}'s "
                    f"episodes (measured from the frames)", fontsize=10, color=TEXT_PRIMARY, x=0.01, ha="left")
    figure.tight_layout(rect=(0, 0.05, 1, 0.96))
    return _save(figure, FIG_DIR, f"{GAME}_region_fill_run_{run.lower()}.png")


REPLAY_COUNTS = [("region_goal", "bar as a goal\n(alone or\nwith others)"),
                 ("counter", "bar as a counter /\nfull bar =\ngame over"),
                 ("unsupported_game_over", "game-over rule\nthe frames do\nnot support"),
                 ("all_claims_match", "all claims\nmatch the\nmeasured facts"),
                 ("claim_removed", "\"fill the bar\"\nline marked and\nremoved")]
CONDITION_NAME = {"C": "C: Fix B + C (#20's build)", "D": "D: C + Fix D (#22's build)"}
CONDITION_COLOUR = {"C": SLOT3, "D": SLOT4}


def figure_replay_counts(review: dict[str, Any]) -> str:
    rows = review["rows"]
    figure, grid = plt.subplots(1, 2, figsize=(12.4, 4.6), facecolor=SURFACE, sharey=True,
                                gridspec_kw={"width_ratios": [4, 5]})
    n = max(r["outputs"] for r in rows.values()) or 1
    for axes, number in zip(grid, ("1", "2")):
        _style(axes, grid_axis="y")
        counts = REPLAY_COUNTS if number == "2" else REPLAY_COUNTS[:4]
        xs = np.arange(len(counts))
        width = 0.36
        for offset, condition in zip((-width / 2, width / 2), ("C", "D")):
            row = rows[f"{number}{condition}"]
            values = [row.get(key, 0) for key, _label in counts]
            bars = axes.bar(xs + offset, values, width, color=CONDITION_COLOUR[condition], edgecolor=SURFACE,
                            linewidth=2, zorder=3, label=f"{CONDITION_NAME[condition]}, {row['outputs']} outputs")
            for bar, value in zip(bars, values):
                axes.annotate(f"{value}", (bar.get_x() + bar.get_width() / 2, value), textcoords="offset points",
                              xytext=(0, 3), ha="center", va="bottom", fontsize=9, color=TEXT_PRIMARY)
        axes.set_xticks(xs)
        axes.set_xticklabels([label for _key, label in counts], fontsize=8, color=TEXT_PRIMARY)
        axes.set_ylim(0, n + 2)
        axes.set_title({"1": "input 1: #16's round-5 Meta input", "2": "input 2: #20's round-3 Meta input"}[number],
                       fontsize=9.5, color=TEXT_PRIMARY, loc="left")
        axes.legend(loc="upper center", bbox_to_anchor=(0.5, -0.3), ncol=2, frameon=False, fontsize=8,
                    labelcolor=TEXT_PRIMARY)
    grid[0].set_ylabel(f"Meta LLM outputs (of {n} per input and condition)", fontsize=9, color=TEXT_PRIMARY)
    figure.suptitle("ft09: offline replay test, C (Fix B + C) vs D (+ Fix D), Qwen3.8-27B, temperature 0.3; "
                    "each output judged by hand (review.json)", fontsize=10.5, color=TEXT_PRIMARY, x=0.01, ha="left")
    figure.tight_layout(rect=(0, 0, 1, 0.94))
    return _save(figure, FIG_DIR, "replay_counts.png")


# ---------------------------------------------------------------------------


def main() -> int:
    archives = {run: report16.load_archive(path) for run, path in ROOTS.items()}
    rows = {run: report16.round_rows(a) for run, a in archives.items()}
    edits = {run: report16.edit_rows(ROOTS[run], a) for run, a in archives.items()}
    overs = {run: game_overs(ROOTS[run], a) for run, a in archives.items()}
    figures = [figure_score(rows, archives), figure_clear_rate(rows), figure_game_overs(overs)]
    per_run: dict[str, Any] = {}
    for run in MINE:
        root, archive = ROOTS[run], archives[run]
        parent = report16.final_parent(archive)
        bars = bar_episodes(root, archive, parent)
        cleared = {e["seed"]: e["actions_used"] if e["solved"] else None
                   for e in report16.version(archive, parent)["episodes"]}
        figures.append(figure_region_fill(run, bars, cleared))
        name = f"{GAME}-run{run}"
        report16.FIG_DIR = f"{FIG_DIR}/run_{run.lower()}"   # #16's figure functions save to this directory
        report16.PART_TEXT[name] = report16.PART_TEXT[GAME]
        # Run B's round 5 wrote no child ("no valid edits"); #16's lineage colours rounds by decision.
        DECISION_STYLE.setdefault("no valid edits", {"colour": TEXT_SECONDARY, "marker": "_", "label": "no child"})
        figures += [report16.figure_lineage(name, rows[run], edits[run]),
                    report16.figure_seed_scores(name, rows[run], archive)]
        click_map, click_stats = report16.figure_click_map(name, root, archive)
        replay, replay_info = report16.figure_replay(name, root, archive)
        figures += [click_map, replay]
        state = json.load(open(os.path.join(root, "run_state.json"), encoding="utf-8"))
        per_run[run] = {
            "run": root, "status": state["status"], "round": state["round"], "stage": state["stage"],
            "parent": parent, "models": state.get("models"), "notes": state.get("notes"),
            "rounds": rows[run], "edits": edits[run], "checks": report16.check_rows(archive),
            "failures": report16.failure_rows(root, archive), "model_call_failures": model_failures(run),
            "clears": clear_rows(root, archive),
            "region_fill": {"version": bars["version"], "bars": bars["bars"],
                            "game_overs": {e["seed"]: e["game_overs"] for e in bars["episodes"]},
                            "resets_by_player": {e["seed"]: e["resets"] for e in bars["episodes"]}},
            "bar_goal_lines": bar_goal_rows(root, archive),
            "checked_claims": checked_claims(archive),
            "episode_ends": {r: dict(c) for r, c in report17.end_reasons(archive).items()},
            "game_overs": overs[run], "click_map": click_stats, "replay": replay_info,
            "paths": {"archive": f"{root}/archive.json", "rejected_edits": f"{root}/rejected_edits.jsonl",
                      "trajectories": f"{root}/trajectories/", "frames": f"{root}/frames/",
                      "final_harness": f"{root}/harnesses/{parent}/", "changelog": f"{root}/CHANGELOG.md",
                      "meta_inputs_and_outputs": f"{root}/reports/round_<n>/"},
        }
    reference = fix_d.reference_v0(load_cfg(gap.CONFIG))
    reviews = [row for run in MINE for record in archives[run]["rounds"]
               if os.path.exists(os.path.join(ROOTS[run], "reports", f"round_{record['round']}", "attempts.json"))
               for row in gap.one_round(run, ROOTS[run], record, reference)]
    review_path = f"{OUT_DIR}/replay/review.json"
    replay_test = None
    if os.path.exists(review_path):
        replay_test = json.load(open(review_path, encoding="utf-8"))
        figures.append(figure_replay_counts(replay_test))
    report = {
        "runs": per_run, "claims_reviews": reviews,
        "comparison": {run: report16.comparison(rows[run], archives[run], edits[run], None) for run in ROOTS},
        "rounds_by_run": {run: [{k: r[k] for k in ("round", "version", "score_mean", "clears", "cost_mean",
                                                   "decision")} for r in rows[run]] for run in ROOTS},
        "game_overs_by_run": overs,
        "replay_test": replay_test and {"rows": replay_test["rows"]},
        "paths": {"figures": f"{FIG_DIR}/", "replay_test": f"{OUT_DIR}/replay/", "review_gap": f"{OUT_DIR}/gap/"},
        "figures": [f.replace(os.sep, "/") for f in figures if f],
    }
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, "report.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, indent=1, ensure_ascii=False)
    for path in report["figures"]:
        print("wrote", path)
    for run in MINE:
        print(f"Run {run}: final parent {per_run[run]['parent']}; clears "
              f"{[(c['version'], c['seed'], c['actions']) for c in per_run[run]['clears']['clears']]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
