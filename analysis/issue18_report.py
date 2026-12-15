"""Issue #18, final report: figures and tables from the three 10-round runs
(ls20, ft09, vc33 under #16's setting), the final check on seeds 6-10, and
#16's ft09 and vc33 runs for the noise check. No new play.

    python -m analysis.issue18_report     # results/issue18/report.json, tables.md, figures/

Inputs, as copied back from TC1: runs/<game>-v6 (#18), runs/<game>-v4 (#16)
and figures/final_check_v6/final_check.csv (scripts/plot_final_check.py).
Every number comes from the runs' own files: archive.json (the per-round
`measures` and the run `summary` of evolve/measures.py), reports/ and
harnesses/.

Per game, figures:
- <game>_rounds.png    score per round (seeds 1-5, mean +- spread, gate
                       decision, a line after round 5); best-so-far score
                       with the plateau start; player tokens per clear;
                       actions per cleared episode
- <game>_tokens.png    player tokens of every cleared episode by round;
                       best-so-far score against cumulative run tokens
- <game>_harness.png   harness size per round: skills; prompt, steps,
                       skills and notes characters
- <game>_lineage.png   v0 -> v10, the gate decision each round and the edits
                       dropped at Validate by check
- <game>_replay.png    the cheapest clear (fewest player tokens) of best@r10
                       on seeds 1-5
"""

from __future__ import annotations

import csv
import json
import os
from collections import Counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch

os.environ.setdefault("OPERATION_MODE", "offline")

from analysis import issue16_report as report16  # noqa: E402
from analysis.evolution import DECISION_STYLE, _save  # noqa: E402
from analysis.figures import GRID, SURFACE, TEXT_PRIMARY, TEXT_SECONDARY, _style  # noqa: E402
from evolve.action_loop import load_frames, read_records  # noqa: E402
from evolve.harness import load_harness  # noqa: E402
from evolve.measures import clear_actions, efficiency, player_tokens  # noqa: E402
from evolve.replay import tool_calls  # noqa: E402

GAMES = ("ls20", "ft09", "vc33")
NOISE_GAMES = ("ft09", "vc33")   # #16 ran these with the same setting, seeds and v0
OUT_DIR = os.path.join("results", "issue18")
FIG_DIR = os.path.join(OUT_DIR, "figures")
FINAL_CSV = os.path.join("figures", "final_check_v6", "final_check.csv")
SNAPSHOT = 5
STYLE = dict(DECISION_STYLE)
STYLE["no valid edits"] = {"colour": TEXT_SECONDARY, "marker": "_", "label": "no child (every edit dropped)"}


def run_root(game: str, tag: str = "v6") -> str:
    return os.path.join("runs", f"{game}-{tag}")


def _read_json(path: str) -> Any:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------


def round_rows(archive: dict[str, Any]) -> list[dict[str, Any]]:
    """One row per round, from the round's `measures` and its child's episodes."""
    versions = {v["version"]: v for v in archive["versions"]}
    rows = []
    for entry in archive["rounds"]:
        m = entry.get("measures") or {}
        child = entry.get("child")
        v = versions.get(child) if child else None
        eff = m.get("candidate_efficiency") or {}
        best = m.get("best_so_far") or {}
        edits = m.get("edits") or {}
        episodes = (v or {}).get("episodes") or []
        reason = ((v or {}).get("gate") or {}).get("reason")
        if entry["round"] == 0:
            reason = "v0 is the starting parent"
        elif child is None:
            reason = "every proposed edit was dropped at Validate"
        rows.append({
            "round": entry["round"], "version": child, "parent": entry.get("parent_before"),
            "decision": entry["decision"], "reason": reason,
            "score_mean": v["score_mean"] if v else None, "score_std": v["score_std"] if v else None,
            "scores": {int(e["seed"]): e["score"] for e in episodes},
            "clears": eff.get("n_clears"), "n": eff.get("n_episodes"), "clear_rate": eff.get("clear_rate"),
            "tokens_per_clear": eff.get("tokens_per_clear"),
            "tokens_per_cleared_episode": eff.get("tokens_per_cleared_episode"),
            "actions_per_cleared_episode": eff.get("actions_per_cleared_episode"),
            "cheapest_clear": eff.get("cheapest_clear"), "tokens_per_episode": eff.get("tokens_per_episode"),
            "score_per_1m_tokens": eff.get("score_per_1m_tokens"),
            "clear_episodes": [{"seed": int(e["seed"]), "tokens": player_tokens(e), "actions": clear_actions(e)}
                               for e in episodes if e.get("solved")],
            "end_reasons": dict(Counter(e["end_reason"] for e in episodes)),
            "cell_errors": sum(int(e.get("cell_errors") or 0) for e in episodes),
            "parse_failures": sum(int(e.get("parse_failures") or 0) for e in episodes),
            "player_tokens": int(m.get("player_tokens") or 0), "meta_tokens": int(m.get("meta_tokens") or 0),
            "run_tokens_cumulative": m.get("run_tokens_cumulative"), "wall_s": m.get("wall_s"),
            "best_version": best.get("version"), "best_score": best.get("score_mean"),
            "best_tokens_per_clear": (best.get("efficiency") or {}).get("tokens_per_clear"),
            "proposed": int(edits.get("proposed") or 0), "dropped": int(edits.get("dropped") or 0),
            "repeat_drops": int(edits.get("repeat_drops") or 0), "dropped_by_check": edits.get("dropped_by_check") or {},
            "attempts": int(edits.get("attempts") or 0),
            "meta_input_chars": (m.get("meta_input") or {}).get("chars"),
            "rejected_section_chars": (m.get("meta_input") or {}).get("rejected_section_chars"),
            "harness": m.get("candidate_harness_size"), "best_harness": m.get("best_harness_size"),
            "edits_written": [f"{e['what']} ({e['source']})" for e in (v or {}).get("edits_accepted") or []],
        })
    return rows


def meta_blocks(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The Meta LLM's behaviour in rounds 1-5 and 6-10: repeat rate, share of
    edits dropped, size of its input."""
    out = {}
    for name, first, last in (("rounds 1-5", 1, SNAPSHOT), ("rounds 6-10", SNAPSHOT + 1, 10)):
        block = [r for r in rows if first <= r["round"] <= last]
        proposed = sum(r["proposed"] for r in block)
        inputs = [r["meta_input_chars"] for r in block if r["meta_input_chars"]]
        rejected = [r["rejected_section_chars"] for r in block if r["rejected_section_chars"] is not None]
        out[name] = {
            "proposed": proposed, "dropped": sum(r["dropped"] for r in block),
            "repeat_drops": sum(r["repeat_drops"] for r in block),
            "repeat_rate": round(sum(r["repeat_drops"] for r in block) / proposed, 3) if proposed else None,
            "dropped_share": round(sum(r["dropped"] for r in block) / proposed, 3) if proposed else None,
            "children": sum(1 for r in block if r["version"]),
            "meta_input_chars_mean": round(float(np.mean(inputs))) if inputs else None,
            "meta_input_chars_max": max(inputs) if inputs else None,
            "rejected_section_chars_max": max(rejected) if rejected else None,
            "meta_tokens": sum(r["meta_tokens"] for r in block),
        }
    return out


def failure_modes(root: str, archive: dict[str, Any]) -> dict[str, Any]:
    """How the candidates' episodes ended in rounds 0-5 vs 6-10, their cell
    errors and parse failures, and the most common errors in the first and the
    last analysis (what the Meta LLM was shown)."""
    versions = {v["version"]: v for v in archive["versions"]}
    out: dict[str, Any] = {}
    for name, first, last in (("rounds 0-5", 0, SNAPSHOT), ("rounds 6-10", SNAPSHOT + 1, 10)):
        episodes = [e for r in archive["rounds"] if first <= r["round"] <= last and r.get("child")
                    for e in versions[r["child"]]["episodes"]]
        out[name] = {
            "episodes": len(episodes), "end_reasons": dict(Counter(e["end_reason"] for e in episodes)),
            "cell_errors_per_episode": round(float(np.mean([e.get("cell_errors") or 0 for e in episodes])), 2)
            if episodes else None,
            "parse_failures_per_episode": round(float(np.mean([e.get("parse_failures") or 0 for e in episodes])), 2)
            if episodes else None,
        }
    for label, round_index in (("first analysis", 1), ("last analysis", 10)):
        data = _read_json(os.path.join(root, "reports", f"round_{round_index}", "analysis.json"))
        out[label] = {"version": data["version"], "common_errors": data.get("common_errors", [])[:4]}
    return out


def harness_diff(root: str, before: str, after: str) -> dict[str, Any]:
    """What changed between two harness versions: skills added, removed or
    changed, and the prompt and step text that changed."""
    a = load_harness(before, os.path.join(root, "harnesses"))
    b = load_harness(after, os.path.join(root, "harnesses"))
    return {
        "from": before, "to": after,
        "skills_added": sorted(set(b.skills) - set(a.skills)),
        "skills_removed": sorted(set(a.skills) - set(b.skills)),
        "skills_changed": sorted(k for k in set(a.skills) & set(b.skills) if a.skills[k] != b.skills[k]),
        "prompts_changed": {k: [len(a.prompts.get(k, "")), len(b.prompts.get(k, ""))]
                            for k in sorted(set(a.prompts) | set(b.prompts)) if a.prompts.get(k) != b.prompts.get(k)},
        "steps": [len(a.steps), len(b.steps)], "steps_changed": a.steps != b.steps,
    }


def path_rows(rows: list[dict[str, Any]], first: int, last: int) -> list[dict[str, Any]]:
    """The accepted versions in rounds first..last: what each wrote and what it
    did to the score and tokens per clear on seeds 1-5."""
    return [{"round": r["round"], "version": r["version"], "edits": r["edits_written"], "score_mean": r["score_mean"],
             "clears": r["clears"], "tokens_per_clear": r["tokens_per_clear"],
             "actions_per_cleared_episode": r["actions_per_cleared_episode"]}
            for r in rows if first <= r["round"] <= last and r["decision"] == "accepted"]


def noise_check(game: str, rows18: list[dict[str, Any]]) -> dict[str, Any]:
    """Rounds 0-5 of #18 against #16's run (same setting, seeds 1-5, same v0)."""
    archive = report16.load_archive(run_root(game, "v4"))
    versions = {v["version"]: v for v in archive["versions"]}
    rows16 = []
    for entry in archive["rounds"]:
        v = versions.get(entry.get("child")) if entry.get("child") else None
        eff = efficiency(v["episodes"]) if v else {}
        best = versions[entry["parent_after"]]
        rows16.append({"round": entry["round"], "version": entry.get("child"), "decision": entry.get("decision"),
                       "score_mean": v["score_mean"] if v else None, "clears": eff.get("n_clears"),
                       "tokens_per_clear": eff.get("tokens_per_clear"), "best_version": best["version"],
                       "best_score": best["score_mean"], "player_model": (v or {}).get("player_model")})
    pairs = [(a, b) for a in rows16 for b in rows18 if a["round"] == b["round"] and a["round"] <= SNAPSHOT]
    candidate_diffs = [abs(a["score_mean"] - b["score_mean"]) for a, b in pairs
                       if a["score_mean"] is not None and b["score_mean"] is not None]
    best_diffs = [abs(a["best_score"] - b["best_score"]) for a, b in pairs]
    return {
        "rounds_16": rows16,
        "rounds_18": [{k: r[k] for k in ("round", "version", "decision", "score_mean", "clears", "tokens_per_clear",
                                         "best_version", "best_score")} for r in rows18 if r["round"] <= SNAPSHOT],
        "v0_score": [rows16[0]["score_mean"], rows18[0]["score_mean"]],
        "best_at_r5": [[rows16[SNAPSHOT]["best_version"], rows16[SNAPSHOT]["best_score"]],
                       [rows18[SNAPSHOT]["best_version"], rows18[SNAPSHOT]["best_score"]]],
        "candidate_mean_abs_diff": round(float(np.mean(candidate_diffs)), 4) if candidate_diffs else None,
        "candidate_max_abs_diff": round(max(candidate_diffs), 4) if candidate_diffs else None,
        "best_so_far_max_abs_diff": round(max(best_diffs), 4) if best_diffs else None,
    }


def final_check_rows() -> list[dict[str, Any]]:
    with open(FINAL_CSV, encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def version_efficiency(archive: dict[str, Any], name: str) -> dict[str, Any]:
    entry = report16.version(archive, name)
    eff = efficiency(entry["episodes"])
    return {"version": name, "score_mean": entry["score_mean"], "clear_rate": eff["clear_rate"],
            "tokens_per_clear": eff["tokens_per_clear"]}


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------


def _round_axis(axes: plt.Axes, label: bool = True) -> None:
    _style(axes)
    axes.set_xticks(range(0, 11))
    axes.set_xlim(-0.6, 10.6)
    axes.axvline(SNAPSHOT + 0.5, color=TEXT_SECONDARY, linestyle=(0, (4, 3)), linewidth=1)
    if label:
        axes.text(SNAPSHOT + 0.47, 0.5, "best@r5 taken here", transform=axes.get_xaxis_transform(), fontsize=7,
                  color=TEXT_SECONDARY, va="center", ha="right", rotation=90)
    axes.set_xlabel("round", color=TEXT_SECONDARY)


def _no_child(axes: plt.Axes, x: int, text: str = "no child") -> None:
    axes.text(x, 0.03, text, rotation=90, ha="center", va="bottom", fontsize=7.5, color=TEXT_SECONDARY,
              transform=axes.get_xaxis_transform())


def _decision_legend(figure: plt.Figure, rows: list[dict[str, Any]]) -> None:
    """One legend for the gate decisions, under the figure's title."""
    seen = list(dict.fromkeys(r["decision"] for r in rows))
    handles = [Line2D([], [], color=STYLE[d]["colour"], marker=STYLE[d]["marker"], linestyle="", markersize=7,
                      label=STYLE[d]["label"]) for d in seen]
    figure.legend(handles=handles, fontsize=8.5, frameon=False, loc="upper center", bbox_to_anchor=(0.5, 0.955),
                  ncol=len(handles))


def figure_rounds(game: str, rows: list[dict[str, Any]], summary: dict[str, Any]) -> str:
    figure, grid = plt.subplots(2, 2, figsize=(14, 8.8), facecolor=SURFACE)
    (score, best), (tpc, actions) = grid
    rng = np.random.default_rng(18)
    for axes in grid.flat:
        _round_axis(axes)
    for row in rows:
        x, style = row["round"], STYLE[row["decision"]]
        if row["version"] is None:
            for axes in (score, tpc, actions):
                _no_child(axes, x)
            continue
        seeds = sorted(row["scores"])
        score.scatter(x + rng.uniform(-0.17, 0.17, len(seeds)), [row["scores"][s] for s in seeds], s=14,
                      color=style["colour"], alpha=0.45, zorder=2)
        score.errorbar([x], [row["score_mean"]], yerr=[[row["score_std"]], [row["score_std"]]], fmt=style["marker"],
                       color=style["colour"], markersize=8, capsize=3, zorder=3)
        score.text(x, 1.07, row["version"], ha="center", fontsize=7.5, color=TEXT_PRIMARY)
        if row["tokens_per_clear"]:
            tpc.bar(x, row["tokens_per_clear"], width=0.6, color=style["colour"], alpha=0.85, zorder=2)
        else:
            _no_child(tpc, x, "no clear")
        clears = row["clear_episodes"]
        if clears:
            actions.scatter(x + rng.uniform(-0.15, 0.15, len(clears)), [c["actions"] for c in clears], s=18,
                            color=style["colour"], alpha=0.6, zorder=2)
            actions.scatter([x], [row["actions_per_cleared_episode"]], marker="_", s=380, linewidths=2.4,
                            color=style["colour"], zorder=3)
        else:
            _no_child(actions, x, "no clear")
    score.set_ylim(-0.05, 1.14)
    score.set_ylabel("goal-progress score (0–1)", color=TEXT_SECONDARY)
    score.set_title("Score of each round's candidate on seeds 1–5\n(dots = seeds, marker ± bar = mean ± std)",
                    fontsize=10, color=TEXT_PRIMARY, loc="left")
    _decision_legend(figure, rows)

    xs = [r["round"] for r in rows]
    best.step(xs, [r["best_score"] for r in rows], where="post", color=TEXT_PRIMARY, linewidth=1.8, zorder=2)
    for row in rows:
        if row["decision"] in ("accepted", "baseline"):
            style = STYLE[row["decision"]]
            best.scatter([row["round"]], [row["best_score"]], color=style["colour"], marker=style["marker"], s=60, zorder=3)
            best.annotate(f"{row['best_version']} ({row['best_score']:.2f})", (row["round"], row["best_score"]),
                          textcoords="offset points", xytext=(0, 9), ha="center", fontsize=8, color=TEXT_PRIMARY)
    plateau = summary.get("plateau_start")
    if plateau is not None:
        best.axvline(plateau, color=STYLE["rejected"]["colour"], linewidth=1.4)
        best.text(plateau + 0.1, 0.06, f"plateau starts at round {plateau}\n(no version accepted in the next 3 rounds)",
                  fontsize=8, color=STYLE["rejected"]["colour"], transform=best.get_xaxis_transform())
    else:
        best.text(0.02, 0.95, f"plateau start: none (last version accepted in round {summary['last_accepted_round']};\n"
                  "a 3-round window after it runs past round 10)", fontsize=8, color=TEXT_SECONDARY,
                  transform=best.transAxes, va="top")
    best.set_ylim(-0.05, 1.14)
    best.set_ylabel("best-so-far score (0–1)", color=TEXT_SECONDARY)
    best.set_title("Best-so-far score: the parent after each round's gate, on seeds 1–5", fontsize=10,
                   color=TEXT_PRIMARY, loc="left")

    best_tpc = [r["best_tokens_per_clear"] if r["best_tokens_per_clear"] else np.nan for r in rows]
    tpc.step(xs, best_tpc, where="post", color=TEXT_PRIMARY, linewidth=1.6, zorder=3, label="best-so-far version")
    tpc.set_yscale("log")
    tpc.set_ylabel("player tokens per clear (log scale)", color=TEXT_SECONDARY)
    tpc.set_title("Player tokens per clear: all tokens of the round's 5 episodes ÷ clears\n(bars = candidate, "
                  "line = best-so-far version)", fontsize=10, color=TEXT_PRIMARY, loc="left")
    tpc.legend(fontsize=7.5, frameon=False, loc="upper right")

    actions.set_ylim(0, 215)
    actions.set_ylabel("actions to clear (count; budget 200)", color=TEXT_SECONDARY)
    actions.set_title("Actions per cleared episode (dots = each clear, bar = median)", fontsize=10,
                      color=TEXT_PRIMARY, loc="left")
    figure.suptitle(f"{game}: 10 rounds (#18)", fontsize=13, fontweight="bold", color=TEXT_PRIMARY)
    figure.tight_layout(rect=(0, 0, 1, 0.94))
    return _save(figure, FIG_DIR, f"{game}_rounds.png")


def figure_tokens(game: str, rows: list[dict[str, Any]]) -> str:
    figure, (dots, cost) = plt.subplots(1, 2, figsize=(14, 4.8), facecolor=SURFACE)
    rng = np.random.default_rng(18)
    _round_axis(dots)
    for row in rows:
        if row["version"] is None:
            _no_child(dots, row["round"])
            continue
        if not row["clear_episodes"]:
            _no_child(dots, row["round"], "no clear")
            continue
        style = STYLE[row["decision"]]
        dots.scatter(row["round"] + rng.uniform(-0.15, 0.15, len(row["clear_episodes"])),
                     [c["tokens"] for c in row["clear_episodes"]], s=26, color=style["colour"], marker=style["marker"],
                     alpha=0.75, zorder=2)
    dots.set_yscale("log")
    dots.set_ylabel("player tokens of the cleared episode (log scale)", color=TEXT_SECONDARY)
    dots.set_title("Player tokens of every cleared episode, by round (one dot per clear)", fontsize=10,
                   color=TEXT_PRIMARY, loc="left")
    _decision_legend(figure, rows)

    _style(cost)
    xs = [r["run_tokens_cumulative"] / 1e6 for r in rows]
    cost.step(xs, [r["best_score"] for r in rows], where="post", color=TEXT_PRIMARY, linewidth=1.6, zorder=2)
    for x, row in zip(xs, rows):
        style = STYLE[row["decision"]]
        cost.scatter([x], [row["best_score"]], color=style["colour"], marker=style["marker"] or "o", s=40, zorder=3)
        if row["version"]:   # a round with no child spends only Meta tokens: its point sits on the previous one
            cost.annotate(str(row["round"]), (x, row["best_score"]), textcoords="offset points", xytext=(0, -13),
                          ha="center", fontsize=7.5, color=TEXT_SECONDARY)
    cost.axvline(xs[SNAPSHOT], color=TEXT_SECONDARY, linestyle=(0, (4, 3)), linewidth=1)
    cost.text(xs[SNAPSHOT], 1.08, " end of round 5", fontsize=7.5, color=TEXT_SECONDARY)
    cost.set_ylim(-0.05, 1.14)
    cost.set_xlabel("cumulative run tokens, player + Meta LLM (millions)", color=TEXT_SECONDARY)
    cost.set_ylabel("best-so-far score (0–1)", color=TEXT_SECONDARY)
    cost.set_title("Best-so-far score against what the run had spent (numbers = round)", fontsize=10,
                   color=TEXT_PRIMARY, loc="left")
    figure.suptitle(f"{game}: what the clears cost", fontsize=13, fontweight="bold", color=TEXT_PRIMARY)
    figure.tight_layout(rect=(0, 0, 1, 0.9))
    return _save(figure, FIG_DIR, f"{game}_tokens.png")


def figure_harness(game: str, rows: list[dict[str, Any]]) -> str:
    figure, (skills, chars) = plt.subplots(1, 2, figsize=(14, 4.6), facecolor=SURFACE)
    _round_axis(skills)
    _round_axis(chars, label=False)
    xs = [r["round"] for r in rows]
    for row in rows:
        if row["harness"] is None:
            _no_child(skills, row["round"])
            continue
        skills.bar(row["round"], row["harness"]["skills"], width=0.6, color=STYLE[row["decision"]]["colour"],
                   alpha=0.8, zorder=2)
        chars.scatter([row["round"]], [row["harness"]["system_prompt_chars"]], color=STYLE[row["decision"]]["colour"],
                      marker=STYLE[row["decision"]]["marker"], s=36, zorder=3)
    skills.step(xs, [r["best_harness"]["skills"] for r in rows], where="post", color=TEXT_PRIMARY, linewidth=1.6,
                zorder=3, label="best-so-far version")
    skills.set_ylabel("skills (count)", color=TEXT_SECONDARY)
    skills.set_title("Skills in each candidate (bars) and in the best-so-far version (line)", fontsize=10,
                     color=TEXT_PRIMARY, loc="left")
    skills.legend(fontsize=7.5, frameon=False, loc="upper left")
    series = (("system prompt as the player sees it", "system_prompt_chars", TEXT_PRIMARY),
              ("skills' source", "skill_chars", STYLE["accepted"]["colour"]),
              ("strategy notes", "notes_chars", STYLE["baseline"]["colour"]),
              ("steps", "step_chars", STYLE["rejected"]["colour"]))
    for label, key, colour in series:
        chars.step(xs, [r["best_harness"][key] for r in rows], where="post", color=colour, linewidth=1.6, label=label)
    chars.set_ylabel("characters", color=TEXT_SECONDARY)
    chars.set_title("Harness text of the best-so-far version (lines); candidates' system prompt (markers)",
                    fontsize=10, color=TEXT_PRIMARY, loc="left")
    chars.legend(fontsize=7.5, frameon=False, loc="center left", bbox_to_anchor=(0.0, 0.62))
    figure.suptitle(f"{game}: harness size per round", fontsize=13, fontweight="bold", color=TEXT_PRIMARY)
    figure.tight_layout()
    return _save(figure, FIG_DIR, f"{game}_harness.png")


def figure_lineage(game: str, rows: list[dict[str, Any]]) -> str:
    """Top lane: the parent line (a box where a version became the parent).
    Bottom lane: children the gate rejected, or "no child". Under each round:
    edits proposed and dropped at Validate, by check."""
    figure, axes = plt.subplots(figsize=(17, 5.4), facecolor=SURFACE)
    axes.set_axis_off()
    axes.plot([0, 10], [1, 1], color=GRID, linewidth=3, zorder=1)
    for row in rows:
        x, style = row["round"], STYLE[row["decision"]]
        axes.text(x, 1.42, f"r{x}", ha="center", fontsize=9, fontweight="bold", color=TEXT_PRIMARY)
        if row["version"] is None:
            axes.text(x, 0.0, "no child", ha="center", va="center", fontsize=8, color=TEXT_SECONDARY)
        else:
            y = 1.0 if row["decision"] in ("accepted", "baseline") else 0.0
            if x > 0:
                axes.annotate("", xy=(x - 0.36, y), xytext=(x - 1 + 0.2, 0.86 if y == 0 else 1.0),
                              arrowprops={"arrowstyle": "-|>", "color": style["colour"], "linewidth": 1.5,
                                          "linestyle": "solid" if y == 1 else (0, (4, 3)), "shrinkA": 0, "shrinkB": 0})
            axes.add_patch(FancyBboxPatch((x - 0.36, y - 0.18), 0.72, 0.36, boxstyle="round,pad=0.02",
                                          facecolor=SURFACE, edgecolor=style["colour"], linewidth=2, zorder=3))
            axes.text(x, y + 0.06, row["version"], ha="center", va="center", fontsize=10, fontweight="bold",
                      color=TEXT_PRIMARY, zorder=4)
            axes.text(x, y - 0.08, f"{row['score_mean']:.2f} · {row['clears']}/{row['n']}", ha="center", va="center",
                      fontsize=7.5, color=TEXT_SECONDARY, zorder=4)
        if x == 0:
            continue
        drops = sorted(row["dropped_by_check"].items(), key=lambda kv: -kv[1])
        lines = [f"proposed {row['proposed']}", f"dropped {row['dropped']}"]
        lines += [f"{check} ×{n}" for check, n in drops[:3]]
        axes.text(x, -0.34, "\n".join(lines), ha="center", va="top", fontsize=7, color=TEXT_PRIMARY, linespacing=1.3)
    axes.text(-0.5, 1.0, "parent\nline", ha="right", va="center", fontsize=8, color=TEXT_SECONDARY)
    axes.text(-0.5, 0.0, "rejected", ha="right", va="center", fontsize=8, color=TEXT_SECONDARY)
    axes.text(-0.5, -0.34, "Validate", ha="right", va="top", fontsize=8, color=TEXT_SECONDARY)
    handles = [Line2D([], [], color=STYLE[d]["colour"], linewidth=2, label=STYLE[d]["label"])
               for d in ("baseline", "accepted", "rejected")]
    axes.legend(handles=handles, fontsize=8, frameon=False, loc="upper right", bbox_to_anchor=(1.0, 1.12), ncol=3)
    axes.set_xlim(-1.2, 10.6)
    axes.set_ylim(-1.25, 1.55)
    axes.set_title(f"{game}: harness lineage v0 → v10 (box: version, mean score · clears on seeds 1–5), "
                   "gate decision per round, edits dropped at Validate by check", fontsize=11, color=TEXT_PRIMARY,
                   loc="left")
    return _save(figure, FIG_DIR, f"{game}_lineage.png")


def figure_replay(game: str, root: str, archive: dict[str, Any], name: str,
                  max_panels: int = 10) -> tuple[str, dict[str, Any]]:
    """The cheapest clear (fewest player tokens) of version `name` on seeds 1-5."""
    entry = report16.version(archive, name)
    cleared = [e for e in entry["episodes"] if e["solved"]]
    episode = min(cleared, key=lambda e: (player_tokens(e), e["seed"]))
    frames = load_frames(report16._local(episode["frames"], root))
    records = read_records(report16._local(episode["trajectory"], root))
    actions = [a for r in tool_calls(records) for a in r.get("actions") or []]
    picks = sorted(set(np.linspace(0, len(actions) - 1, min(max_panels - 1, len(actions))).round().astype(int)))
    panels = [(int(actions[i]["frame_before"]), actions[i]) for i in picks] + [(len(frames) - 1, None)]
    cols = min(5, len(panels))
    nrows = int(np.ceil(len(panels) / cols))
    figure, grid = plt.subplots(nrows, cols, figsize=(2.6 * cols, 2.9 * nrows + 0.7), facecolor=SURFACE,
                                squeeze=False)
    for index, (frame_index, action) in enumerate(panels):
        axes = grid[index // cols][index % cols]
        report16._board(axes, frames[frame_index])
        if action is None:
            axes.set_title("after the last action: cleared\n(the game shows the next level)", fontsize=8,
                           color=TEXT_PRIMARY)
            continue
        args = action.get("args") or {}
        label = f"step {action['action_index']}: "
        if "x" in args:
            axes.scatter([args["x"]], [args["y"]], s=90, facecolors="none", edgecolors="#ffffff", linewidths=2.2, zorder=3)
            axes.scatter([args["x"]], [args["y"]], s=90, facecolors="none", edgecolors=TEXT_PRIMARY, linewidths=1, zorder=4)
            label += f"click ({args['x']}, {args['y']})"
        else:
            label += action["action"]
        axes.set_title(label, fontsize=8, color=TEXT_PRIMARY)
    for index in range(len(panels), nrows * cols):
        grid[index // cols][index % cols].set_visible(False)
    tokens = player_tokens(episode)
    figure.suptitle(f"{game}: cheapest clear of best@r10 ({name}), seed {episode['seed']} (round "
                    f"{entry['round']}): {clear_actions(episode)} actions, {tokens:,} player tokens, "
                    f"{episode['turns']} turn{'s' if episode['turns'] != 1 else ''}.\nFrame before each shown action (ring = click); last frame = after the clearing action",
                    fontsize=10, color=TEXT_PRIMARY, x=0.01, ha="left")
    figure.subplots_adjust(top=0.84 if nrows > 1 else 0.72, hspace=0.32, wspace=0.06)
    return _save(figure, FIG_DIR, f"{game}_replay.png"), {
        "version": name, "seed": episode["seed"], "round": entry["round"], "actions": clear_actions(episode),
        "player_tokens": tokens, "turns": episode["turns"], "actions_shown": len(panels) - 1,
        "actions_total": len(actions)}


# ---------------------------------------------------------------------------
# Markdown tables
# ---------------------------------------------------------------------------


def _n(value: Any, digits: int = 0) -> str:
    if value is None or value == "":
        return "—"
    if isinstance(value, str):
        try:
            value = float(value)
        except ValueError:
            return value
    return f"{value:,.{digits}f}"


def _tpc(value: Any) -> str:
    return "no clear" if value in (None, "") else _n(value)


def markdown(data: dict[str, Any]) -> str:
    out: list[str] = []
    for game in GAMES:
        g = data["games"][game]
        out += [f"## {game}", "", "### Per round (seeds 1–5)", "",
                "| round | version | parent | mean score | clears | tokens per clear | tokens per cleared ep. (median) "
                "| actions per cleared ep. (median) | tokens per episode (median) | Meta LLM tokens | gate | reason |",
                "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in g["rounds"]:
            if r["version"] is None:
                out.append(f"| {r['round']} | — | {r['parent']} | — | — | — | — | — | — | {_n(r['meta_tokens'])} "
                           f"| no child | {r['reason']} |")
                continue
            out.append(f"| {r['round']} | {r['version']} | {r['parent'] or '—'} | {r['score_mean']:.3f} | "
                       f"{r['clears']}/{r['n']} | {_tpc(r['tokens_per_clear'])} | {_n(r['tokens_per_cleared_episode'])} | "
                       f"{_n(r['actions_per_cleared_episode'], 1 if isinstance(r['actions_per_cleared_episode'], float) else 0)} | "
                       f"{_n(r['tokens_per_episode'])} | {_n(r['meta_tokens'])} | {r['decision']} | {r['reason']} |")
        out += ["", "### Rounds 1–5 vs rounds 6–10", "",
                "| | best before → after | gain | tokens per clear of the best: before → after | accepted | edits proposed "
                "| dropped (by check) | player tokens | Meta LLM tokens | wall time (h) | gain per 1M tokens |",
                "|---|---|---|---|---|---|---|---|---|---|---|"]
        for name, b in g["blocks"].items():
            drops = ", ".join(f"{k} {v}" for k, v in sorted(b["dropped_by_check"].items(), key=lambda kv: -kv[1]))
            out.append(f"| {name} | {b['best_before']['version']} ({b['best_before']['score_mean']}) → "
                       f"{b['best_after']['version']} ({b['best_after']['score_mean']}) | {b['gain']:+.3f} | "
                       f"{_tpc(b['best_before']['tokens_per_clear'])} → {_tpc(b['best_after']['tokens_per_clear'])} | "
                       f"{b['accepted']} | {b['edits_proposed']} | {b['edits_dropped']} ({drops}) | {_n(b['player_tokens'])} | "
                       f"{_n(b['meta_tokens'])} | {b['wall_s'] / 3600:.2f} | {b['gain_per_1m_tokens']} |")
        m = g["meta_blocks"]
        out += ["", "### The Meta LLM, rounds 1–5 vs 6–10", "",
                "| | edits proposed | dropped | share dropped | repeats dropped | repeat rate | rounds with a child "
                "| Meta input, mean / max (chars) | 'Rejected since parent' max (chars) | Meta LLM tokens |",
                "|---|---|---|---|---|---|---|---|---|---|"]
        for name, b in m.items():
            out.append(f"| {name} | {b['proposed']} | {b['dropped']} | {b['dropped_share']:.0%} | {b['repeat_drops']} | "
                       f"{b['repeat_rate']:.0%} | {b['children']}/5 | {_n(b['meta_input_chars_mean'])} / "
                       f"{_n(b['meta_input_chars_max'])} | {_n(b['rejected_section_chars_max'])} | {_n(b['meta_tokens'])} |")
        f = g["failure_modes"]
        out += ["", "### How the candidates' episodes ended", "",
                "| | episodes | end reasons | cell errors per episode | parse failures per episode |", "|---|---|---|---|---|"]
        for name in ("rounds 0-5", "rounds 6-10"):
            b = f[name]
            reasons = ", ".join(f"{k} {v}" for k, v in sorted(b["end_reasons"].items(), key=lambda kv: -kv[1]))
            out.append(f"| {name} | {b['episodes']} | {reasons} | {b['cell_errors_per_episode']} | "
                       f"{b['parse_failures_per_episode']} |")
        d = g["best_r5_to_r10"]
        out += ["", f"### best@r5 ({d['diff']['from']}) → best@r10 ({d['diff']['to']})", ""]
        if d["diff"]["from"] == d["diff"]["to"]:
            out.append("Same version: nothing changed.")
        else:
            out.append(f"- Skills added: {', '.join(d['diff']['skills_added']) or 'none'}; removed: "
                       f"{', '.join(d['diff']['skills_removed']) or 'none'}; changed: {', '.join(d['diff']['skills_changed']) or 'none'}")
            out.append("- Prompts changed (chars before → after): " + (", ".join(
                f"{k} {a} → {b}" for k, (a, b) in d["diff"]["prompts_changed"].items()) or "none"))
            out.append(f"- Steps: {d['diff']['steps'][0]} → {d['diff']['steps'][1]}"
                       f"{' (text changed)' if d['diff']['steps_changed'] else ''}")
            for p in d["path"]:
                out.append(f"- round {p['round']}, {p['version']} accepted: {'; '.join(p['edits'])} → score "
                           f"{p['score_mean']}, {p['clears']}/5 clears, tokens per clear {_tpc(p['tokens_per_clear'])}, "
                           f"median actions per clear {_n(p['actions_per_cleared_episode'], 1)}")
        out.append("")
    out += ["## Final check (seeds 6–10, from final_check.csv)", "",
            "| game | label | version | mean score (min–max) | clears | tokens per clear | tokens per cleared ep. "
            "| actions per cleared ep. | tokens per episode | seeds 1–5 mean |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in data["final_check"]:
        same = f" (= {r['same_as']}, not replayed)" if r["same_as"] else ""
        out.append(f"| {r['game']} | {r['version_label']}{same} | {r['version_id']} | {float(r['score_mean']):.3f} "
                   f"({float(r['score_min']):.2f}–{float(r['score_max']):.2f}) | {r['n_clears']}/{r['n_episodes']} | "
                   f"{_tpc(r['tokens_per_clear'])} | {_n(r['tokens_per_cleared_episode'])} | "
                   f"{_n(r['actions_per_cleared_episode'], 1)} | {_n(r['tokens_per_episode'])} | {float(r['score_mean_seeds_1_5']):.3f} |")
    out += ["", "## Noise check: rounds 0–5, #16 vs #18 (same setting, seeds 1–5, same v0, both on 27B)", "",
            "| game | round | #16 candidate: score, clears, gate | #18 candidate: score, clears, gate | #16 best after | #18 best after |",
            "|---|---|---|---|---|---|"]
    for game in NOISE_GAMES:
        n = data["games"][game]["noise_check"]
        for a, b in zip(n["rounds_16"], n["rounds_18"]):
            def cell(r: dict[str, Any]) -> str:
                return f"{r['version']}: {r['score_mean']:.3f}, {r['clears']}/5, {r['decision']}" if r["version"] else "no child"
            out.append(f"| {game} | {a['round']} | {cell(a)} | {cell(b)} | {a['best_version']} ({a['best_score']:.3f}) | "
                       f"{b['best_version']} ({b['best_score']:.3f}) |")
    out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------------------


def build_game(game: str, final: list[dict[str, Any]]) -> dict[str, Any]:
    root = run_root(game)
    archive = report16.load_archive(root)
    summary = archive["summary"]
    rows = round_rows(archive)
    snaps = {label: s["version"] for label, s in archive["snapshots"].items()}
    figures = [figure_rounds(game, rows, summary), figure_tokens(game, rows), figure_harness(game, rows),
               figure_lineage(game, rows)]
    replay_path, replay = figure_replay(game, root, archive, snaps["best@r10"])
    figures.append(replay_path)
    seen = {label: version_efficiency(archive, name) for label, name in snaps.items()}
    unseen = {r["version_label"]: r for r in final if r["game"] == game}
    out = {
        "run_dir": root.replace(os.sep, "/"), "snapshots": snaps, "summary": {
            k: summary[k] for k in ("plateau_start", "plateau_window", "last_accepted_round", "last_improvement_round",
                                    "player_tokens", "meta_tokens", "time_used_s")},
        "rounds": rows, "blocks": summary["blocks"], "meta_blocks": meta_blocks(rows),
        "failure_modes": failure_modes(root, archive),
        "best_r5_to_r10": {"diff": harness_diff(root, snaps["best@r5"], snaps["best@r10"]),
                           "path": path_rows(rows, SNAPSHOT + 1, 10)},
        "seeds_1_5": seen, "seeds_6_10": unseen, "replay": replay,
        "figures": [p.replace(os.sep, "/") for p in figures],
    }
    if game in NOISE_GAMES:
        out["noise_check"] = noise_check(game, rows)
    return out


def main() -> int:
    final = final_check_rows()
    data = {"games": {game: build_game(game, final) for game in GAMES}, "final_check": final}
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, "report.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=1)
    with open(os.path.join(OUT_DIR, "tables.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(markdown(data))
    for game in GAMES:
        for path in data["games"][game]["figures"]:
            print("wrote", path)
    print("wrote", os.path.join(OUT_DIR, "report.json"), "and tables.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
