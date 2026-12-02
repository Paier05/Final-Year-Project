"""Issue #17: tables and figures from the ft09 v5 run (Fix B), with #16's ft09
v4 run for comparison. No new play; works on a run that is not finished yet
(only the versions already evaluated are drawn).

    python -m analysis.issue17_report     # results/issue17/report.json, results/issue17/figures/

Inputs: runs/ft09-v5 (#17) and runs/ft09-v4 (#16), as copied back from TC1.

Figures:
- ft09_score_per_round.png   seeds 1-5 per version, mean +- spread, gate
                             decision, #16's mean and clears per round
- ft09_clear_rate.png        clears per round, #17 next to #16
- ft09_bar_level.png         bar fill over each cleared episode, game overs,
                             restarts and the clear marked (only if a clear)
- ft09_seed_scores.png       the score's one part per version and seed
- ft09_cost.png              cost per round; score vs cost per version
- ft09_lineage.png           v0 -> latest, gate decisions, Validate drops by check
- ft09_episode_ends.png      how each episode ended, per round, #17 next to #16
- ft09_frame_evidence.png, ft09_click_map.png, ft09_replay.png
                             as in #16, for v0 and the final parent

Text: every "How the clear happened" block, and what the Meta LLM wrote
about the bar, game over and restarts in each round (its analysis, its
edits, and the fact-check labels of those claims), for #17 and #16.
"""

from __future__ import annotations

import json
import os
import re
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
from evolve import clear_block
from evolve.action_loop import load_frames, read_records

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


# What the Meta LLM wrote about the bar and game over ("Did Fix B work?").
TOPIC = re.compile(r"\b(bar|game[ _-]?over|restarts?|restarted|resets?|lives?)\b", re.IGNORECASE)


def end_reasons(archive: dict[str, Any]) -> dict[int, Counter]:
    return {v["round"]: Counter("cleared" if e["solved"] else e["end_reason"] for e in v["episodes"])
            for v in archive["versions"]}


def _episodes(root: str, archive: dict[str, Any]) -> list[dict[str, Any]]:
    """Every episode of the run, with its records and frames path."""
    out = []
    for entry in archive["versions"]:
        for episode in entry["episodes"]:
            out.append({"version": entry["version"], "round": entry["round"], "seed": episode["seed"],
                        "solved": episode["solved"],
                        "records": read_records(report16._local(episode["trajectory"], root)),
                        "frames": report16._local(episode["frames"], root)})
    return out


def clears(root: str, archive: dict[str, Any]) -> tuple[list[list[int]], list[dict[str, Any]]]:
    """The run's bar(s), and the block of every cleared episode, as Analyze builds it."""
    episodes = _episodes(root, archive)
    bars = clear_block.bar_regions(episodes)
    blocks = []
    for episode in episodes:
        if not episode["solved"]:
            continue
        made = clear_block.block(episode, bars, episode["round"], episode["version"])
        blocks.append({"version": episode["version"], "round": episode["round"], "seed": episode["seed"],
                       "lines": made["lines"], "facts": made["facts"],
                       "bar_series": bar_series(episode, bars)})
    return [list(b) for b in bars], blocks


def bar_series(episode: dict[str, Any], bars: list[tuple[int, int, int, int]]) -> list[dict[str, Any]]:
    """Each bar's fill before every action up to the clear (cells that differ
    from the episode's first frame). For the figure only: the Meta LLM never
    sees this."""
    frames = load_frames(episode["frames"])
    first = np.asarray(frames[0])
    actions = clear_block._actions(episode["records"])
    index = clear_block._clear_index(actions)
    out = []
    for r0, c0, r1, c1 in bars:
        start = first[r0:r1 + 1, c0:c1 + 1]
        points = []
        for item in actions[:index + 1]:
            frame = np.asarray(frames[item["frame_before"]])
            if frame.shape == first.shape:
                points.append([int(item["action_index"]), int((frame[r0:r1 + 1, c0:c1 + 1] != start).sum())])
        out.append({"rows": [r0, r1], "cols": [c0, c1], "total": int(start.size), "points": points})
    return out


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text or "") if TOPIC.search(s)]


def topic_mentions(root: str, archive: dict[str, Any]) -> list[dict[str, Any]]:
    """Per round: the Meta LLM's sentences about the bar, game over or
    restarts (its analysis and its edits), and the fact-check labels of the
    knowledge claims that mention them."""
    rows = []
    for round_info in archive["rounds"]:
        if round_info["round"] == 0:
            continue
        round_index = round_info["round"]
        analysis, edits = [], []
        for attempt in report16._attempts(root, round_index):
            meta = attempt.get("meta") or {}
            analysis += _sentences(meta.get("analysis") or "")
            for edit in meta.get("edits") or []:
                found = _sentences(f"{edit.get('content') or ''}\n{edit.get('rationale') or ''}")
                if found:
                    edits.append({"attempt": attempt["attempt"],
                                  "edit": f"{edit.get('op')} {edit.get('target')} {edit.get('name') or ''}".strip(),
                                  "sentences": found})
        child = round_info.get("child")
        claims = ((report16.version(archive, child).get("factcheck") or {}).get("claims") or []) if child else []
        rows.append({"round": round_index, "child": child, "decision": round_info.get("decision"),
                     "analysis": analysis, "edits": edits,
                     "claims": [{k: c.get(k) for k in ("edit", "what", "quote", "kind", "label", "evidence")}
                                for c in claims if TOPIC.search(c.get("quote") or "")]})
    return rows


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


def figure_clear_rate(rows: list[dict[str, Any]], rows16: list[dict[str, Any]]) -> str:
    rounds = [r["round"] for r in rows]
    by16 = {r["round"]: r for r in rows16}
    figure, axes = plt.subplots(figsize=(8.8, 3.8), facecolor=SURFACE)
    _style(axes, grid_axis="y")
    width = 0.36
    for offset, data, run, colour in ((-width / 2 - 0.02, {r["round"]: r for r in rows}, "#17", SLOT3),
                                      (width / 2 + 0.02, by16, "#16", RUN16)):
        values = [data[r]["clears"] if r in data else 0 for r in rounds]
        bars = axes.bar(np.array(rounds) + offset, values, width, color=colour, zorder=3, label=run)
        for bar, r, value in zip(bars, rounds, values):
            text = f"{value}/{data[r]['n']}" if r in data else "-"
            axes.annotate(text, (bar.get_x() + bar.get_width() / 2, value), textcoords="offset points",
                          xytext=(0, 2), ha="center", fontsize=8, color=TEXT_PRIMARY)
    axes.set_xticks(rounds)
    axes.set_xticklabels([f"round {r}\n{next(x['version'] for x in rows if x['round'] == r)}" for r in rounds],
                         fontsize=8)
    axes.set_ylim(0, 5.4)
    axes.set_ylabel("episodes that cleared Level 1 (of 5)", fontsize=9, color=TEXT_PRIMARY)
    axes.set_title(f"{GAME}: clear rate per round, #17 vs #16 (seeds 1-5)", fontsize=11, color=TEXT_PRIMARY,
                   loc="left")
    axes.legend(frameon=False, fontsize=8.5, loc="upper left")
    return _save(figure, FIG_DIR, f"{GAME}_clear_rate.png")


def figure_bar_level(blocks: list[dict[str, Any]]) -> str | None:
    if not blocks:
        return None
    figure, grid = plt.subplots(len(blocks), 1, figsize=(8.8, 2.4 * len(blocks) + 0.8), facecolor=SURFACE,
                                squeeze=False)
    for axes, item in zip(grid[:, 0], blocks):
        _style(axes, grid_axis="y")
        facts = item["facts"]
        for series in item["bar_series"]:
            xs, ys = zip(*series["points"]) if series["points"] else ((), ())
            axes.step(xs, [100 * y / series["total"] for y in ys], where="post", color=ROUND_COLOUR[0], linewidth=1.6,
                      label=f"bar rows {series['rows'][0]}-{series['rows'][1]}, cols {series['cols'][0]}-"
                            f"{series['cols'][1]}")
        for restart in facts["restarts"]:
            colour = ROUND_COLOUR[1] if restart["kind"] == "game over" else TEXT_SECONDARY
            axes.axvline(restart["step"], color=colour, linewidth=1.2, linestyle=(0, (4, 3)))
        axes.axvline(facts["clear_step"], color=SLOT3, linewidth=2)
        axes.set_ylim(0, 105)
        axes.set_ylabel("bar filled (%)", fontsize=8.5, color=TEXT_PRIMARY)
        axes.set_title(f"{item['version']} (round {item['round']}), seed {item['seed']}: cleared at step "
                       f"{facts['clear_step']}, {len(facts['game_overs'])} game over(s) before",
                       fontsize=9.5, color=TEXT_PRIMARY, loc="left")
    grid[-1, 0].set_xlabel("step (actions taken)", fontsize=8.5, color=TEXT_PRIMARY)
    handles = [Line2D([], [], color=ROUND_COLOUR[0], linewidth=1.6, label="bar fill before each action"),
               Line2D([], [], color=ROUND_COLOUR[1], linestyle=(0, (4, 3)), label="game over, then restart"),
               Line2D([], [], color=TEXT_SECONDARY, linestyle=(0, (4, 3)), label="RESET by the player"),
               Line2D([], [], color=SLOT3, linewidth=2, label="level cleared")]
    figure.legend(handles=handles, frameon=False, fontsize=8, ncol=4, loc="lower center", bbox_to_anchor=(0.5, 0.0))
    figure.suptitle(f"{GAME}: bar level over each cleared episode (measured from the frames; not shown to the "
                    f"Meta LLM)", fontsize=11, color=TEXT_PRIMARY, x=0.01, ha="left")
    figure.tight_layout(rect=(0, 0.05, 1, 0.97))
    return _save(figure, FIG_DIR, f"{GAME}_bar_level.png")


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
    edits16 = report16.edit_rows(ROOT16, archive16)
    bars, blocks = clears(ROOT17, archive)
    figures = [
        figure_score(rows, rows16, archive, note),
        figure_clear_rate(rows, rows16),
        figure_bar_level(blocks),
        report16.figure_seed_scores(GAME, rows, archive),
        report16.figure_cost(GAME, rows, archive, []),
        report16.figure_lineage(GAME, rows, edits),
        figure_episode_ends(archive, archive16),
        report16.figure_frame_evidence(GAME, ROOT17, archive),
    ]
    click_map, click_stats = report16.figure_click_map(GAME, ROOT17, archive)
    replay, replay_info = report16.figure_replay(GAME, ROOT17, archive)
    figures += [click_map, replay]
    parent = report16.final_parent(archive)
    report = {
        "run": ROOT17, "status": state["status"], "round": state["round"], "stage": state["stage"],
        "parent": state["parent_version"], "models": state.get("models"),
        "paths": {"archive": f"{ROOT17}/archive.json", "rejected_edits": f"{ROOT17}/rejected_edits.jsonl",
                  "trajectories": f"{ROOT17}/trajectories/", "frames": f"{ROOT17}/frames/",
                  "final_harness": f"{ROOT17}/harnesses/{parent}/", "changelog": f"{ROOT17}/CHANGELOG.md",
                  "figures": FIG_DIR.replace(os.sep, "/") + "/"},
        "rounds": rows, "edits": edits, "checks": report16.check_rows(archive),
        "failures": report16.failure_rows(ROOT17, archive),
        "bars": bars, "clear_blocks": blocks,
        "topic_mentions": {"issue17": topic_mentions(ROOT17, archive), "issue16": topic_mentions(ROOT16, archive16)},
        "comparison": {"issue17": report16.comparison(rows, archive, edits, None),
                       "issue16": report16.comparison(rows16, archive16, edits16, None)},
        "issue16_rounds": [{k: r[k] for k in ("round", "version", "score_mean", "clears", "cost_mean", "decision")}
                           for r in rows16],
        "episode_ends": {"issue17": {r: dict(c) for r, c in end_reasons(archive).items()},
                         "issue16": {r: dict(c) for r, c in end_reasons(archive16).items()}},
        "click_map": click_stats, "replay": replay_info,
        "figures": [f.replace(os.sep, "/") for f in figures if f],
    }
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, "report.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, indent=1, ensure_ascii=False)
    for path in report["figures"]:
        print("wrote", path)
    print(f"clears: {len(blocks)}; bars: {bars}; final parent: {parent}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
