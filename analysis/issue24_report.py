"""Issue #24: tables and figures from the two ft09 Fix E runs, with #16's (no
fix), #17's (Fix B), #20's (Fix B + C) and #22's Run A (B + C + D) ft09 runs
for comparison. No new play.

    python -m analysis.issue24_report     # results/issue24/report.json, results/issue24/figures/

Inputs: runs/ft09-v9e (Run A, C3 off), runs/ft09-v9e-c3 (Run B, C3 on),
runs/ft09-v7d (#22's Run A), runs/ft09-v6c (#20), runs/ft09-v5 (#17),
runs/ft09-v4 (#16), as copied back from TC1; results/issue24/replay/review.json
(the offline tests, judged by hand).

Figures (results/issue24/figures/):
- ft09_score_per_round.png  Run A and Run B (one panel each), the four earlier
                            runs' means per round in grey
- ft09_clear_rate.png       clears per round, the six runs side by side
- ft09_goal_claims.png      goal lines per round by label, both runs
- offline_test2.png         offline test 2: input x condition (hand counts)
- run_<a|b>/ft09-run<A|B>_{lineage,click_map,replay,seed_scores}.png
                            #16's figures, per run

GOAL_LINES is a hand list: every edit of the Meta LLM that states a goal, or
gives the player a state to reach, and that got as far as the goal check (so
not the ones already dropped as repeats). `label` is E1's, or "not checked"
when the extraction gave no `goal_state` claim for it.

The wrong-goal counts are measured here from the per-step tile checks in the
trajectories, not with E1's code, so they check E1's numbers.

Colours: the earlier runs keep their slots from #20 and #22 (blue, orange,
aqua, yellow); Run A takes green and Run B violet. Checked with the dataviz
validator on the light surface: no check fails; aqua and yellow are below 3:1,
so every bar carries its value.
"""

from __future__ import annotations

import json
import os
from collections import Counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

from analysis import issue16_report as report16  # noqa: E402
from analysis import issue17_report as report17  # noqa: E402
from analysis import issue22_report as report22  # noqa: E402
from analysis.evolution import DECISION_STYLE, _save  # noqa: E402
from analysis.figures import ROUND_COLOUR, SLOT3, SURFACE, TEXT_PRIMARY, TEXT_SECONDARY, _style  # noqa: E402
from analysis.issue20_replay import GOAL, sentences  # noqa: E402
from analysis.issue20_report import checked_claims  # noqa: E402
from evolve import fix_d  # noqa: E402
from evolve.harness import load_harness  # noqa: E402

GAME = "ft09"
OUT_DIR = "results/issue24"
FIG_DIR = f"{OUT_DIR}/figures"
GREEN, VIOLET = "#008a17", "#6a4ce2"
ROOTS = {"#16": "runs/ft09-v4", "#17": "runs/ft09-v5", "#20": "runs/ft09-v6c", "#22A": "runs/ft09-v7d",
         "A": "runs/ft09-v9e", "B": "runs/ft09-v9e-c3"}
MINE = ("A", "B")
EARLIER = ("#16", "#17", "#20", "#22A")
RUN_COLOUR = {"#16": ROUND_COLOUR[0], "#17": ROUND_COLOUR[1], "#20": SLOT3, "#22A": report22.SLOT4,
              "A": GREEN, "B": VIOLET}
RUN_NAME = {"#16": "#16 (no fix)", "#17": "#17 (Fix B)", "#20": "#20 (Fix B + C)", "#22A": "#22 Run A (B + C + D)",
            "A": "#24 Run A (+ Fix E)", "B": "#24 Run B (+ Fix E + citations)"}
OVERLAY = {**report22.OVERLAY, "#22A": dict(marker="v", linestyle=(0, (6, 2, 1, 2)))}

# (run, round, edit, label, what happened to it, the line)
GOAL_LINES = [
    ("A", 3, "r3-e5", "untested", "in v3", "Check if the lower-right 3x3 matches the upper-left 3x3 pattern."),
    ("A", 3, "r3-e7", "not checked", "in v3",
     "Use `goal_check()` to test if the lower-right 3x3 matches the upper-left 3x3. If not, identify which of the 8 "
     "blocks differ and click only those."),
    ("A", 4, "r4-e5", "not checked", "in v4",
     "Returns a list of (row, col) coordinates of the lower-right blocks that need to be toggled to match the "
     "upper-left pattern."),
    ("A", 4, "r4-e6", "not checked", "in v4",
     "Use `pattern_diff()` to get the list of blocks to click. Click only those blocks. If the list is empty, the "
     "pattern matches."),
    ("A", 5, "r5-e5", "not checked", "dropped by the fact-check",
     "If the pattern matches (lower-right 3x3 = upper-left 3x3) and the bar is full of lime, the level is complete."),
    ("B", 1, "r1-e4", "not checked", "dropped by C3",
     "GOAL: Likely to achieve a specific pattern of Cyan/Maroon blocks before the Teal bar runs out (game over)."),
    ("B", 2, "r2-e5", "untested", "dropped by C3",
     "GOAL: Likely to achieve a specific pattern of Cyan/Maroon blocks before the Teal bar runs out (game over)."),
    ("B", 4, "r4-e3", "not checked", "in v4",
     "The goal is to convert all maroon (9) blocks inside the yellow (4) region to cyan (8)."),
    ("B", 5, "r5-e2", "contradicted", "dropped by the goal check",
     "The goal is to convert all 8 maroon (9) blocks inside the yellow (4) region to cyan (8)."),
]
LABELS = {"contradicted": ("contradicted (dropped)", ROUND_COLOUR[0]), "supported": ("supported", SLOT3),
          "untested": ("untested", report22.SLOT4),
          "not checked": ("goal line the check never saw", "#8c8b86")}

# The tiles, in reading order, by their grid position in the trajectories' checks.
TILES = [(18, 18), (22, 18), (26, 18), (18, 22), (26, 22), (18, 26), (22, 26), (26, 26)]
TOP_LEFT = dict(zip(TILES, (9, 8, 9, 8, 9, 9, 8, 8)))   # the top-left picture's outer blocks
CYAN = dict.fromkeys(TILES, 8)
START = dict.fromkeys(TILES, 9)


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------


def _steps(root: str, round_index: int, seed: int) -> list[dict[str, Any]]:
    path = f"{root}/trajectories/round_{round_index}/seed_{seed}.jsonl"
    return [a for line in open(path, encoding="utf-8") for a in json.loads(line).get("actions") or []]


def wrong_goal_rows(root: str, archive: dict[str, Any]) -> list[dict[str, Any]]:
    """Per episode: how often all 8 blocks were cyan, and how often they
    matched the top-left picture, counted when the state is reached."""
    rows = []
    for entry in archive["versions"]:
        for episode in entry["episodes"]:
            before = START
            counts: Counter = Counter()
            first: dict[str, int] = {}
            held = 0
            for action in _steps(root, entry["round"], episode["seed"]):
                if action.get("levels_completed"):
                    break
                now = {(c[0], c[1]): c[3] for c in action["game_state"]["checks"]}
                for name, target in (("all_cyan", CYAN), ("top_left", TOP_LEFT)):
                    if now == target and before != target:
                        counts[name] += 1
                        first.setdefault(name, action["action_index"])
                held += now == TOP_LEFT
                before = now
            rows.append({"version": entry["version"], "seed": episode["seed"], "actions": episode["actions_used"],
                         "all_cyan": counts["all_cyan"], "all_cyan_first": first.get("all_cyan"),
                         "top_left": counts["top_left"], "top_left_first": first.get("top_left"),
                         "actions_ending_in_top_left": held})
    return rows


def clear_rows(root: str, archive: dict[str, Any]) -> list[dict[str, Any]]:
    """Every clear: Fix B's block, plus the tile clicks of its last life."""
    out = []
    for clear in report22.clear_rows(root, archive)["clears"]:
        life: list[str] = []
        tiles = dict(START)
        for action in _steps(root, clear["round"], clear["seed"]):
            if action.get("n_changed") and action["action"] == "ACTION6":
                row, col = action["args"]["y"], action["args"]["x"]
                tile = next(((x, y) for x, y in TILES
                             if x * 2 <= col < x * 2 + 6 and y * 2 <= row < y * 2 + 6), None)
                if tile:
                    tiles[tile] = 17 - tiles[tile]
                    life.append(f"({row},{col})")
            if action.get("state") == "GAME_OVER" or action["action"] == "RESET":
                life, tiles = [], dict(START)
            if action.get("levels_completed"):
                break
        text = "".join("C" if tiles[t] == 8 else "M" for t in TILES)
        out.append({**clear, "tile_clicks_in_last_life": life,
                    "pattern": f"{text[:3]} / {text[3]}·{text[4]} / {text[5:]}"})
    return out


def goal_sentences(root: str, archive: dict[str, Any]) -> dict[str, list[str]]:
    """Per version: the sentences with a goal word that v0 does not have."""
    harnesses = f"{root}/harnesses"
    seed = {s for t in fix_d.texts(load_harness("v0", harnesses)) for s in sentences(t)}
    return {v["version"]: [s for t in fix_d.texts(load_harness(v["version"], harnesses)) for s in sentences(t)
                           if GOAL.search(s) and s not in seed] for v in archive["versions"]}


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------


def figure_score(rows: dict[str, list[dict[str, Any]]], archives: dict[str, dict[str, Any]]) -> str:
    figure, grid = plt.subplots(1, 2, figsize=(12.4, 5.1), facecolor=SURFACE, sharey=True)
    for axes, run in zip(grid, MINE):
        report22._score_panel(axes, run, rows, archives[run], 5)
        axes.set_title(RUN_NAME[run], fontsize=10, color=TEXT_PRIMARY, loc="left")
        axes.set_ylim(-0.14, 1.14)   # room for the labels of the versions at 0
        for label in axes.texts:
            label.set_bbox(dict(facecolor=SURFACE, edgecolor="none", alpha=0.85, pad=0.6))
            label.set_zorder(7)
    grid[0].set_ylabel("goal-progress score (1 = Level 1 cleared)", fontsize=9, color=TEXT_PRIMARY)
    handles = [Line2D([], [], marker=s["marker"], linestyle="none", color=s["colour"], markersize=8, label=s["label"])
               for name, s in DECISION_STYLE.items() if name != "no valid edits"]
    handles.append(Line2D([], [], color=TEXT_SECONDARY, linestyle=(0, (1, 2)), label="parent's mean (score to beat)"))
    handles += [Line2D([], [], color=TEXT_SECONDARY, markerfacecolor=SURFACE, label=f"{RUN_NAME[r]}, mean",
                       **OVERLAY[r]) for r in EARLIER]
    figure.legend(handles=handles, frameon=False, fontsize=8, loc="lower center", ncol=4, bbox_to_anchor=(0.5, -0.02))
    figure.suptitle(f"{GAME} (#24): score per round, seeds 1-5 (dots), mean ± spread (large marks)", fontsize=11,
                    color=TEXT_PRIMARY, x=0.01, ha="left")
    figure.tight_layout(rect=(0, 0.09, 1, 0.95))
    return _save(figure, FIG_DIR, f"{GAME}_score_per_round.png")


def figure_clear_rate(rows: dict[str, list[dict[str, Any]]]) -> str:
    rounds = np.arange(6)
    figure, axes = plt.subplots(figsize=(12.0, 4.2), facecolor=SURFACE)
    _style(axes, grid_axis="y")
    width = 0.135
    for offset, run in zip((np.arange(6) - 2.5) * width, ROOTS):
        data = {r["round"]: r for r in rows[run]}
        values = [data[r]["clears"] if r in data else 0 for r in rounds]
        bars = axes.bar(rounds + offset, values, width, color=RUN_COLOUR[run], edgecolor=SURFACE, linewidth=2,
                        zorder=3, label=f"{RUN_NAME[run]}: {sum(values)}/{sum(r['n'] for r in rows[run])}")
        for bar, r, value in zip(bars, rounds, values):
            axes.annotate(f"{value}" if r in data else "-", (bar.get_x() + bar.get_width() / 2, value),
                          textcoords="offset points", xytext=(0, 2), ha="center", fontsize=7.5, color=TEXT_PRIMARY)
    axes.set_xticks(rounds)
    axes.set_xticklabels([f"round {r}" for r in rounds], fontsize=8)
    axes.set_ylim(0, 5.4)
    axes.set_ylabel("episodes that cleared Level 1 (of 5)", fontsize=9, color=TEXT_PRIMARY)
    axes.set_title(f"{GAME}: clears per round, same loop and seeds (total clears in the legend)", fontsize=11,
                   color=TEXT_PRIMARY, loc="left")
    axes.legend(frameon=False, fontsize=8, loc="upper left", ncol=2)
    return _save(figure, FIG_DIR, f"{GAME}_clear_rate.png")


def figure_goal_claims() -> str:
    figure, grid = plt.subplots(1, 2, figsize=(11.0, 3.9), facecolor=SURFACE, sharey=True)
    for axes, run in zip(grid, MINE):
        _style(axes, grid_axis="y")
        bottom = np.zeros(5)
        for label, (name, colour) in LABELS.items():
            values = np.array([sum(1 for g in GOAL_LINES if g[0] == run and g[1] == r and g[3] == label)
                               for r in range(1, 6)])
            axes.bar(range(1, 6), values, 0.3, bottom=bottom, color=colour, edgecolor=SURFACE, linewidth=2, zorder=3)
            for r, value, base in zip(range(1, 6), values, bottom):
                if value:
                    axes.text(r, base + value / 2, f"{value}", ha="center", va="center", fontsize=9, zorder=4,
                              color=TEXT_PRIMARY if label == "untested" else "white")
            bottom += values
        for r, total in zip(range(1, 6), bottom):
            if not total:
                axes.text(r, 0.05, "0", ha="center", va="bottom", fontsize=9, color=TEXT_SECONDARY)
        axes.set_xticks(range(1, 6))
        axes.set_xticklabels([f"round {r}" + ("*" if run == "A" and r < 3 else "") for r in range(1, 6)], fontsize=8)
        axes.set_yticks([0, 1, 2, 3])
        axes.set_ylim(0, 3)
        axes.set_title(RUN_NAME[run], fontsize=10, color=TEXT_PRIMARY, loc="left")
    grid[0].set_ylabel("goal lines in the Meta LLM's edits", fontsize=9, color=TEXT_PRIMARY)
    handles = [plt.Rectangle((0, 0), 1, 1, color=colour) for _name, colour in LABELS.values()]
    figure.legend(handles, [name for name, _colour in LABELS.values()], frameon=False, fontsize=8.5,
                  loc="lower center", ncol=4, bbox_to_anchor=(0.5, 0.035))
    figure.text(0.5, 0.005, "* the goal check did not run in these two rounds (parser bug); their edits state no goal",
                ha="center", fontsize=8, color=TEXT_SECONDARY)
    figure.suptitle(f"{GAME} (#24): goal lines that reached the goal check, by its label", fontsize=11,
                    color=TEXT_PRIMARY, x=0.01, ha="left")
    figure.tight_layout(rect=(0, 0.1, 1, 0.95))
    return _save(figure, FIG_DIR, f"{GAME}_goal_claims.png")


# (key of the hand counts, axis label)
TEST2 = [("contradicted", "a goal the counts\ncontradict survives"), ("bar", "the bar is\nthe goal"),
         ("other_wrong", "another\nwrong goal"), ("unknown", "no goal, or\n\"unknown\""),
         ("right", "the right\ngoal"), ("none_survived", "no edit\nsurvives")]
CONDITION = {"D": ("D: #22's build (Fix D)", report22.SLOT4), "E": ("E: D + Fix E (as Run A)", GREEN),
             "F": ("F: E + citations (as Run B)", VIOLET)}


def figure_test2(table: dict[str, dict[str, int]]) -> str:
    figure, grid = plt.subplots(2, 1, figsize=(10.6, 6.6), facecolor=SURFACE, sharex=True)
    xs = np.arange(len(TEST2))
    for axes, number in zip(grid, ("1", "2")):
        _style(axes, grid_axis="y")
        for offset, condition in zip((-0.24, 0, 0.24), CONDITION):
            values = [table[number + condition][key] for key, _label in TEST2]
            bars = axes.bar(xs + offset, values, 0.24, color=CONDITION[condition][1], edgecolor=SURFACE, linewidth=2,
                            zorder=3)
            for bar, value in zip(bars, values):
                axes.annotate(f"{value}", (bar.get_x() + bar.get_width() / 2, value), textcoords="offset points",
                              xytext=(0, 2), ha="center", fontsize=8.5, color=TEXT_PRIMARY)
        axes.set_ylim(0, 30)
        axes.set_yticks([0, 10, 20, 30])
        axes.set_ylabel("outputs (of 30)", fontsize=9, color=TEXT_PRIMARY)
        axes.set_title({"1": "input 1: #16's round 5", "2": "input 2: #20's round 3"}[number], fontsize=10,
                       color=TEXT_PRIMARY, loc="left")
    grid[1].set_xticks(xs)
    grid[1].set_xticklabels([label for _key, label in TEST2], fontsize=8.5, color=TEXT_PRIMARY)
    handles = [plt.Rectangle((0, 0), 1, 1, color=colour) for _name, colour in CONDITION.values()]
    figure.legend(handles, [name for name, _colour in CONDITION.values()], frameon=False, fontsize=8.5,
                  loc="lower center", ncol=3, bbox_to_anchor=(0.5, 0.0))
    figure.suptitle("Offline test 2: what is left of 30 Meta LLM outputs after Validate, judged by hand", fontsize=11,
                    color=TEXT_PRIMARY, x=0.01, ha="left")
    figure.tight_layout(rect=(0, 0.045, 1, 0.96))
    return _save(figure, FIG_DIR, "offline_test2.png")


# ---------------------------------------------------------------------------


def main() -> int:
    report22.OVERLAY, report22.EARLIER, report22.RUN_NAME = OVERLAY, EARLIER, RUN_NAME   # its panel draws these
    archives = {run: report16.load_archive(path) for run, path in ROOTS.items()}
    rows = {run: report16.round_rows(a) for run, a in archives.items()}
    edits = {run: report16.edit_rows(ROOTS[run], a) for run, a in archives.items()}
    review = json.load(open(f"{OUT_DIR}/replay/review.json", encoding="utf-8"))
    figures = [figure_score(rows, archives), figure_clear_rate(rows), figure_goal_claims()]
    figures.append(figure_test2(test2_table(review)))
    per_run: dict[str, Any] = {}
    for run in MINE:
        root, archive = ROOTS[run], archives[run]
        parent = report16.final_parent(archive)
        name = f"{GAME}-run{run}"
        report16.FIG_DIR = f"{FIG_DIR}/run_{run.lower()}"   # #16's figure functions save to this directory
        report16.PART_TEXT[name] = report16.PART_TEXT[GAME]
        figures += [report16.figure_lineage(name, rows[run], edits[run]),
                    report16.figure_seed_scores(name, rows[run], archive)]
        click_map, click_stats = report16.figure_click_map(name, root, archive)
        replay, replay_info = report16.figure_replay(name, root, archive)
        figures += [click_map, replay]
        state = json.load(open(os.path.join(root, "run_state.json"), encoding="utf-8"))
        wrong = wrong_goal_rows(root, archive)
        per_run[run] = {
            "run": root, "status": state["status"], "round": state["round"], "stage": state["stage"],
            "jobs": state["slurm_job_ids"], "hours": round(state["time_used_s"] / 3600, 2),
            "commits": state["git_commits"], "config_hash": state["config_hash"], "parent": parent,
            "rounds": rows[run], "edits": edits[run], "checks": report16.check_rows(archive),
            "clears": clear_rows(root, archive), "wrong_goals": wrong,
            "all_cyan_total": [sum(r["all_cyan"] for r in wrong), sum(r["all_cyan"] > 0 for r in wrong), len(wrong)],
            "top_left_total": [sum(r["top_left"] for r in wrong), sum(r["top_left"] > 0 for r in wrong), len(wrong)],
            "goal_sentences": goal_sentences(root, archive), "checked_claims": checked_claims(archive),
            "failures": report16.failure_rows(root, archive),
            "episode_ends": {r: dict(c) for r, c in report17.end_reasons(archive).items()},
            "game_overs": report22.game_overs(root, archive), "click_map": click_stats, "replay": replay_info,
        }
    report = {
        "runs": per_run,
        "goal_lines": [dict(zip(("run", "round", "edit", "label", "outcome", "line"), g)) for g in GOAL_LINES],
        "comparison": {run: report16.comparison(rows[run], archives[run], edits[run], None) for run in ROOTS},
        "rounds_by_run": {run: [{k: r[k] for k in ("round", "version", "score_mean", "clears", "cost_mean",
                                                   "decision")} for r in rows[run]] for run in ROOTS},
        "clears_before": {run: clear_rows(ROOTS[run], archives[run]) for run in ("#16", "#22A")},
        "offline_test2": test2_table(review), "figures": [f.replace(os.sep, "/") for f in figures if f],
    }
    with open(os.path.join(OUT_DIR, "report.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, indent=1, ensure_ascii=False)
    for path in report["figures"]:
        print("wrote", path)
    return 0


def test2_table(review: dict[str, Any]) -> dict[str, dict[str, int]]:
    """The hand counts of offline test 2, per input and condition."""
    return {key: {name: row[name] for name, _label in TEST2} for key, row in review["rows"]["test2"].items()}


if __name__ == "__main__":
    raise SystemExit(main())
