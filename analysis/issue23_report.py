"""Issue #23, final report: figures and tables from the three 15-round runs
(ls20, ft09, vc33, playing past Level 1 with 400 actions), the final check and
the control on seeds 6-10, and #18's runs for the comparison. No new play.

    python -m analysis.issue23_report [--runs runs] [--out results/issue23]

Writes report.json, tables.md and figures/. Every number comes from the runs'
own files, as copied back from TC1:
- runs/<game>-v8            archive.json, trajectories (the evolution rounds);
  runs/ft09-v8/archive.before_remeasure.json (v1's first evaluation)
- runs/final_check_v8, runs/final_check_v8_early (ft09's v0 and v1, played
  beside rounds 14 and 15), runs/control_v8
- runs/<game>-v8-500a       the cut attempt with 500 actions
- runs/<game>-v6, runs/final_check_v6   #18

Figures: progress_per_round, <game>_lineage, levels_per_round,
tokens_per_level, actions_per_level, final_check, vs_issue18, wrong_goal.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import statistics as st
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, Patch

from analysis.evolution import DECISION_STYLE, _save
from analysis.figures import GRID, SURFACE, TEXT_PRIMARY, TEXT_SECONDARY, _style
from evolve.measures import level_efficiency, player_tokens

GAMES = ("ls20", "ft09", "vc33")
ROUNDS = 15
SNAPSHOTS = (5, 10, 15)
BLOCKS = ((1, 5), (6, 10), (11, 15))
ISSUE18 = {"ls20": "v0", "ft09": "v8", "vc33": "v10"}  # #18's final parents = the control
# ft09 v4 and v5: the player's code overwrote the built-in grid() and nearly
# every later turn crashed (fixed from part 10 on). Their scores say nothing.
BROKEN = {("ft09", "v4"), ("ft09", "v5")}
BLUE, ORANGE, GREEN = (DECISION_STYLE[k]["colour"] for k in ("accepted", "rejected", "baseline"))
NEUTRAL = "#c9c7c0"
STYLE = {**DECISION_STYLE, "no valid edits": {"colour": TEXT_SECONDARY, "marker": "_",
                                              "label": "no new version (every edit dropped)"}}


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------


def _json(path: str) -> Any:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _lines(path: str) -> list[dict[str, Any]]:
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def local(path: str, runs: str) -> str:
    """A path stored in a record ("runs/...") under the local runs folder."""
    return os.path.join(runs, *path.replace("\\", "/").split("/")[1:])


# The wrong goal: a sentence that names filling or converting the move-counter
# bar (vc33 row 0, ft09 row 63, ls20's bottom bar) as something to do. Words
# that turn it into a limit, a side effect or a question do not count. A rough
# measure: samples were read by hand (see WORK_LOG-23.md).
_BAR = r"(?:progress bar|\bbar\b|row 0\b|row 63\b|(?:all|remaining|more|last|the)(?: \d+)? orange(?: cells| pixels)?)"
_ACT = r"(?:fill|convert|complet|finish|clear|turn|chang)\w*"
_WANT = re.compile(r"goal|objective|need|must|should|have to|to (?:win|clear|complete|finish|solve|pass)|let me|let's|"
                   r"i'll|i will|continue|keep|plan|hypothesis|try", re.I)
_DO = re.compile(_ACT + r"\b[^.\n]{0,50}?" + _BAR + "|" + _BAR + r"[^.\n]{0,40}?\b(?:to|is|be|becomes?|until) (?:be )?"
                 r"(?:\w+ )?(?:fill|full|convert|complet|yellow|lime|64)\w*", re.I)
_NOT = re.compile(r"game.?over|avoid|before the bar|\blos[et]\b|fail|instead of|n't\b|\bnot\b|limit|countdown|budget|"
                  r"timer|each click|per click|\bwhy\b|\?", re.I)


def names_bar_goal(text: str) -> bool:
    return any(len(s) < 400 and _DO.search(s) and _WANT.search(s) and not _NOT.search(s)
               for s in re.split(r"[.\n;]|\s-\s", text))


def scan(path: str) -> dict[str, Any]:
    """One episode's trajectory: turns, turns without a move, turns that name
    the wrong goal, and what had been spent when Level 1 was first cleared."""
    out: dict[str, Any] = {"path": path, "turns": 0, "no_move": 0, "bar_goal": 0, "actions": 0, "tokens": 0,
                           "errors": 0, "clear_action": None, "clear_tokens": None, "clear_turns": None,
                           "highest_done": 0}
    for record in _lines(path):
        if record.get("type") != "tool_call":
            continue
        actions = record.get("actions") or []
        out["turns"] += 1
        out["no_move"] += not actions
        out["errors"] += bool(record.get("error"))
        out["bar_goal"] += names_bar_goal((record.get("reply") or "") + "\n" + str(record.get("notes") or ""))
        out["actions"] += len(actions)
        out["tokens"] += int(record.get("tokens_in") or 0) + int(record.get("tokens_out") or 0)
        done = int(record.get("levels_completed") or 0)
        out["highest_done"] = max(out["highest_done"], done)
        if done >= 1 and out["clear_action"] is None:
            out |= {"clear_action": out["actions"], "clear_tokens": out["tokens"], "clear_turns": out["turns"]}
    return out


def episode_row(e: dict[str, Any], s: dict[str, Any] | None) -> dict[str, Any]:
    """The fields the report uses, from the run's own episode record; the
    trajectory scan adds what the record does not hold."""
    levels = e.get("per_level") or {}
    best = ((e.get("goal") or {}).get("best_state") or {}).get("action_index")
    total = player_tokens(e)
    cleared = bool(e.get("solved"))
    if s and cleared and s["clear_action"] != e["steps_to_clear"]:
        raise ValueError(f"{s['path']}: Level 1 cleared at {s['clear_action']}, the record says {e['steps_to_clear']}")
    return {
        "seed": int(e["seed"]), "progress": float(e["score"]), "cleared": cleared,
        "clear_action": e.get("steps_to_clear") if cleared else None,
        "clear_tokens": s["clear_tokens"] if s and cleared else None,
        "clear_turns": s["clear_turns"] if s and cleared else None,
        "levels_completed": int(e.get("levels_completed") or 0), "highest_level": int(e.get("highest_level") or 1),
        "actions": int(e["actions_used"]), "turns": int(e["turns"]), "tokens": total, "end": e["end_reason"],
        "game_overs": int(e.get("game_overs") or 0), "wall_s": float(e.get("wall_time_s") or 0),
        "level2": levels.get("2"), "level1": levels.get("1"),
        "efficiency_l1": level_efficiency(e, 1), "human": e.get("human_baselines"),
        "best_at": best, "after_best": int(e["actions_used"]) - int(best) if best is not None and not cleared else None,
        "no_move_share": s["no_move"] / s["turns"] if s and s["turns"] else None,
        "bar_goal": s["bar_goal"] if s else None, "scan_turns": s["turns"] if s else None,
    }


def tokens_per_clear(rows: list[dict[str, Any]]) -> int | None:
    """Tokens up to each Level-1 clear (whole episode if none) / clears, so
    that play after the clear does not count: comparable with #18."""
    clears = sum(r["cleared"] for r in rows)
    return round(sum(r["clear_tokens"] if r["cleared"] else r["tokens"] for r in rows) / clears) if clears else None


def group(rows: list[dict[str, Any]]) -> dict[str, Any]:
    levels = sum(r["levels_completed"] for r in rows)
    return {
        "n": len(rows), "progress": round(st.fmean(r["progress"] for r in rows), 4),
        "min": min(r["progress"] for r in rows), "max": max(r["progress"] for r in rows),
        "std": round(st.pstdev([r["progress"] for r in rows]), 4),
        "clears": sum(r["cleared"] for r in rows), "clear_actions": sorted(r["clear_action"] for r in rows if r["cleared"]),
        "tokens_per_clear": tokens_per_clear(rows), "levels_cleared": levels,
        "tokens_per_level": round(sum(r["tokens"] for r in rows) / levels) if levels else None,
        "tokens_per_episode": round(st.fmean(r["tokens"] for r in rows)),
        "level2_reached": sum(r["highest_level"] >= 2 for r in rows),
        "level2_cleared": sum(r["levels_completed"] >= 2 for r in rows),
        "level2_actions": [int(r["level2"]["actions"]) for r in rows if r["level2"]],
        "level2_turns": [int(r["level2"]["turns"]) for r in rows if r["level2"]],
        "level2_game_overs": [int(r["level2"]["game_overs"]) for r in rows if r["level2"]],
        "efficiency_l1": round(st.fmean(r["efficiency_l1"] or 0.0 for r in rows), 4),
        "ends": dict(Counter(r["end"] for r in rows)),
    }


def load(runs: str) -> dict[str, Any]:
    data: dict[str, Any] = {}
    paths: list[str] = []
    for game in GAMES:
        root = os.path.join(runs, f"{game}-v8")
        archive = _json(os.path.join(root, "archive.json"))
        done = max(r["round"] for r in archive["rounds"])
        if done != ROUNDS:
            raise SystemExit(f"{game}: round {done} of {ROUNDS}; the run is not finished or not fetched")
        final: dict[str, list[dict[str, Any]]] = {}
        same: dict[str, str] = {}
        for place in ("final_check_v8", "final_check_v8_early"):
            for line in _lines(os.path.join(runs, place, game, "results.jsonl")):
                same[line["version_label"]] = line["version_id"]
            for path in sorted(glob.glob(os.path.join(runs, place, game, "reports", "round_*", "episodes.json"))):
                for e in _json(path):
                    final.setdefault(e["version"], []).append(e)
        for r in SNAPSHOTS:  # ft09's early check has no label for round 15: the snapshot says which version it is
            same.setdefault(f"best@r{r}", archive["snapshots"][f"best@r{r}"]["version"])
        for label, version in same.items():
            if len(final.get(version, [])) != 5:
                raise SystemExit(f"{game}: the final check of {label} = {version} has {len(final.get(version, []))}/5 episodes")
        control = _json(os.path.join(runs, "control_v8", game, "reports", "round_0", "episodes.json"))
        old = _json(os.path.join(runs, f"{game}-v6", "archive.json"))
        data[game] = {"archive": archive, "final": final, "labels": same, "control": control, "issue18": old,
                      "cut": sorted(glob.glob(os.path.join(runs, f"{game}-v8-500a", "trajectories", "round_0", "*.jsonl")))}
        episodes = [e for v in archive["versions"] for e in v["episodes"]] + control + [e for v in final.values() for e in v]
        paths += [local(e["trajectory"], runs) for e in episodes] + data[game]["cut"]
    paths = list(dict.fromkeys(paths))
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        scans = {s["path"]: s for s in pool.map(scan, paths, chunksize=4)}
    data["scans"] = scans
    return data


# ---------------------------------------------------------------------------
# Building the report's numbers
# ---------------------------------------------------------------------------


def build(runs: str) -> dict[str, Any]:
    raw = load(runs)
    scans = raw["scans"]

    def rows_of(episodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return sorted((episode_row(e, scans[local(e["trajectory"], runs)]) for e in episodes), key=lambda r: r["seed"])

    old_final = _lines(os.path.join(runs, "final_check_v6", "results.jsonl"))
    out: dict[str, Any] = {"games": {}}
    for game in GAMES:
        g = raw[game]
        archive = g["archive"]
        versions = {v["version"]: v for v in archive["versions"]}
        rounds = []
        for entry in archive["rounds"]:
            v = versions.get(entry.get("child"))
            m = entry.get("measures") or {}
            edits = m.get("edits") or {}
            rows = rows_of(v["episodes"]) if v else []
            rounds.append({
                "round": entry["round"], "version": entry.get("child"), "decision": entry["decision"],
                "parent_after": entry["parent_after"], "parent_progress": versions[entry["parent_after"]]["score_mean"],
                "progress": v["score_mean"] if v else None, "std": v["score_std"] if v else None,
                "cost": v["cost_mean"] if v else None, "gate": v["gate_mean"] if v else None,
                "reason": ((v or {}).get("gate") or {}).get("reason"), "broken": (game, entry.get("child")) in BROKEN,
                "episodes": rows, "summary": group(rows) if rows else None,
                "player_tokens": int(m.get("player_tokens") or 0), "meta_tokens": int(m.get("meta_tokens") or 0),
                "wall_h": round(float(m.get("wall_s") or 0) / 3600, 2),
                "proposed": int(edits.get("proposed") or 0), "dropped": int(edits.get("dropped") or 0),
                "dropped_by_check": edits.get("dropped_by_check") or {},
                "edits": [f"{x['what']} ({x['source']})" for x in (v or {}).get("edits_accepted") or []],
                "bar_goal_share": round(sum(r["bar_goal"] for r in rows) / sum(r["scan_turns"] for r in rows), 4)
                if rows else None,
            })
        blocks = {}
        for first, last in BLOCKS:
            block = [r for r in rounds if first <= r["round"] <= last]
            eps = [e for r in block for e in r["episodes"]]
            drops: Counter = Counter()
            for r in block:
                drops.update(r["dropped_by_check"])
            levels = sum(e["levels_completed"] for e in eps)
            tokens = sum(e["tokens"] for e in eps)
            blocks[f"{first}–{last}"] = {
                "best_before": [rounds[first - 1]["parent_after"], rounds[first - 1]["parent_progress"]],
                "best_after": [rounds[last]["parent_after"], rounds[last]["parent_progress"]],
                "played": sum(bool(r["version"]) for r in block), "accepted": sum(r["decision"] == "accepted" for r in block),
                "episodes": len(eps), "levels_cleared": levels, "tokens": tokens,
                "tokens_per_level": round(tokens / levels) if levels else None,
                "meta_tokens": sum(r["meta_tokens"] for r in block), "wall_h": round(sum(r["wall_h"] for r in block), 1),
                "proposed": sum(r["proposed"] for r in block), "dropped": sum(r["dropped"] for r in block),
                "dropped_by_check": dict(drops),
            }
        played = [e for r in rounds for e in r["episodes"]]
        sound = [e for r in rounds if not r["broken"] for e in r["episodes"]]
        unsolved = [e for e in sound if not e["cleared"] and e["after_best"] is not None]
        final = {v: {"episodes": rows_of(e), "summary": group(rows_of(e))} for v, e in g["final"].items()}
        control = rows_of(g["control"])
        old = g["issue18"]
        old_versions = {v["version"]: v for v in old["versions"]}
        old18 = {}
        for label in ("best@r5", "best@r10"):
            v = old_versions[old["snapshots"][label]["version"]]
            old18[label] = {"version": v["version"], "progress": v["score_mean"],
                            "clears": sum(bool(e["solved"]) for e in v["episodes"]),
                            "clear_actions": sorted(int(e["steps_to_clear"]) for e in v["episodes"] if e["solved"]),
                            "tokens_per_clear": (v.get("efficiency") or {}).get("tokens_per_clear")}
        lines18 = [x for x in old_final if x["game"] == game and x["version_id"] == ISSUE18[game]]
        lines18 = list({int(x["seed"]): x for x in lines18}.values())
        out["games"][game] = {
            "human": archive["versions"][0]["episodes"][0]["human_baselines"],
            "rounds": rounds, "blocks": blocks, "snapshots": {k: v["version"] for k, v in archive["snapshots"].items()},
            "total": group(played) | {
                "player_tokens": sum(r["player_tokens"] for r in rounds), "meta_tokens": sum(r["meta_tokens"] for r in rounds),
                "wall_h": round(sum(r["wall_h"] for r in rounds), 1)},
            "stuck": {
                "episodes": len(unsolved), "after_best_median": st.median(e["after_best"] for e in unsolved),
                "after_best_share": round(st.median(e["after_best"] / max(1, e["actions"]) for e in unsolved), 3),
                "no_move_share_median": round(st.median(e["no_move_share"] for e in sound), 3),
                "used_all_actions": sum(e["end"] == "budget_actions" for e in sound),
                "used_all_actions_cleared": sum(e["end"] == "budget_actions" and e["cleared"] for e in sound)},
            "final": final, "labels": g["labels"], "control": {"harness": ISSUE18[game], "episodes": control,
                                                               "summary": group(control)},
            "control_18": {"clears": sum(bool(x["cleared"]) for x in lines18), "n": len(lines18),
                           "progress": round(st.fmean(float(x["score"]) for x in lines18), 4),
                           "clear_actions": sorted(int(x["steps_to_clear"] or x["actions"]) for x in lines18 if x["cleared"]),
                           "tokens_per_clear": round(sum(int(x["player_tokens"]) for x in lines18)
                                                     / max(1, sum(bool(x["cleared"]) for x in lines18)))
                           if any(x["cleared"] for x in lines18) else None},
            "issue18": old18,
            "issue18_best": [[r["round"], old_versions[r["parent_after"]]["score_mean"]] for r in old["rounds"]],
            "cut_500": [{"seed": int(re.search(r"seed_(\d+)", p).group(1)),  # type: ignore[union-attr]
                         **{k: scans[p][k] for k in ("actions", "turns", "clear_action", "highest_done")}} for p in g["cut"]],
        }
    before = {v["version"]: v for v in _json(os.path.join(runs, "ft09-v8", "archive.before_remeasure.json"))["versions"]}["v1"]
    out["ft09_v1_first"] = {k: before[k] for k in ("score_mean", "cost_mean", "gate_mean", "gate_worst", "n_clears")}
    out["clears"] = clears_list(out)
    return out


def clears_list(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Every Level-1 clear of #23's own harnesses, in play order."""
    out = []
    for game in GAMES:
        g = data["games"][game]
        sets = [(f"round {r['round']}", r["version"], r["episodes"]) for r in g["rounds"] if r["episodes"]]
        sets += [("final check", v, x["episodes"]) for v, x in g["final"].items()]
        for where, version, rows in sets:
            out += [{"game": game, "where": where, "version": version, "seed": e["seed"], "action": e["clear_action"],
                     "tokens": e["clear_tokens"], "turns": e["clear_turns"], "efficiency": e["efficiency_l1"],
                     "level2_actions": int((e["level2"] or {}).get("actions") or 0),
                     "level2_turns": int((e["level2"] or {}).get("turns") or 0), "end": e["end"]}
                    for e in rows if e["cleared"]]
    return out


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------


def _rounds_axis(axes: plt.Axes, label: bool = True) -> None:
    _style(axes)
    axes.set_xticks(range(ROUNDS + 1))
    axes.set_xlim(-0.7, ROUNDS + 0.7)
    if label:
        axes.set_xlabel("round", color=TEXT_SECONDARY)


def _note(axes: plt.Axes, x: float, text: str) -> None:
    axes.text(x, 0.03, text, rotation=90, ha="center", va="bottom", fontsize=7, color=TEXT_SECONDARY, zorder=5,
              transform=axes.get_xaxis_transform(), bbox={"facecolor": SURFACE, "edgecolor": "none", "pad": 1.2})


def _title(figure: plt.Figure, title: str, subtitle: str, y: float = 1.0) -> None:
    figure.suptitle(title, fontsize=13, fontweight="bold", color=TEXT_PRIMARY, x=0.01, ha="left", y=y)
    figure.text(0.01, y - 0.42 / figure.get_figheight(), subtitle, fontsize=9.5, color=TEXT_SECONDARY, ha="left", va="top")


def figure_progress(data: dict[str, Any], out: str) -> str:
    figure, grid = plt.subplots(3, 1, figsize=(12, 10.5), facecolor=SURFACE, sharex=True)
    rng = np.random.default_rng(23)
    for axes, game in zip(grid, GAMES):
        _rounds_axis(axes, label=game == GAMES[-1])
        rounds = data["games"][game]["rounds"]
        axes.step([r["round"] for r in rounds], [r["parent_progress"] for r in rounds], where="post",
                  color=TEXT_PRIMARY, linewidth=1.6, zorder=2)
        for r in rounds:
            x, style = r["round"], STYLE[r["decision"]]
            if not r["version"]:
                _note(axes, x, "no new version")
                continue
            eps = r["episodes"]
            axes.scatter(x + rng.uniform(-0.18, 0.18, len(eps)), [e["progress"] for e in eps], s=16,
                         color=style["colour"], alpha=0.45, zorder=3, linewidths=0)
            axes.scatter([x], [r["progress"]], s=85, marker=style["marker"], color=style["colour"], edgecolors=SURFACE,
                         linewidths=1.5, zorder=4)
            label = r["version"] + (f"\n{r['summary']['clears']}/5" if r["summary"]["clears"] else "")
            axes.text(x, 1.05, label + ("\nbroken" if r["broken"] else ""), ha="center", va="bottom", fontsize=8,
                      color=TEXT_PRIMARY, linespacing=1.15)
        axes.set_ylim(-0.05, 1.27)
        axes.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
        axes.set_ylabel("progress (1 = Level 1 cleared)", color=TEXT_SECONDARY)
        axes.set_title(game, fontsize=11, fontweight="bold", color=TEXT_PRIMARY, loc="left")
    handles = [Line2D([], [], color=STYLE[d]["colour"], marker=STYLE[d]["marker"], linestyle="", markersize=8,
                      label=STYLE[d]["label"]) for d in ("baseline", "accepted", "rejected")]
    handles += [Line2D([], [], color=TEXT_SECONDARY, marker="o", linestyle="", markersize=4, alpha=0.6, label="one episode"),
                Line2D([], [], color=TEXT_PRIMARY, linewidth=1.6, label="best version so far")]
    figure.legend(handles=handles, fontsize=9, frameon=False, loc="lower center", bbox_to_anchor=(0.5, -0.025), ncol=5)
    _title(figure, "Only vc33 found a better version after round 1",
           "Progress of each round's new version on seeds 1–5 (large mark = mean). n/5 = episodes that cleared Level 1. "
           "ft09's v1 is its replay; ft09's v4 and v5 were broken by a harness bug.")
    figure.tight_layout(rect=(0, 0, 1, 0.965))
    return _save(figure, out, "progress_per_round.png")


def figure_lineage(game: str, data: dict[str, Any], out: str) -> str:
    rounds = data["games"][game]["rounds"]
    figure, axes = plt.subplots(figsize=(21, 5.2), facecolor=SURFACE)
    axes.set_axis_off()
    axes.plot([0, ROUNDS], [1, 1], color=GRID, linewidth=3, zorder=1)
    for r in rounds:
        x, style = r["round"], STYLE[r["decision"]]
        axes.text(x, 1.36, f"round {x}", ha="center", fontsize=9, color=TEXT_SECONDARY)
        if r["version"]:
            y = 1.0 if r["decision"] in ("accepted", "baseline") else 0.25
            if x:
                axes.annotate("", xy=(x - 0.37, y) if y == 1 else (x - 0.12, y + 0.19), xytext=(x - 0.62, 1.0), zorder=2,
                              arrowprops={"arrowstyle": "-|>", "color": style["colour"], "linewidth": 1.5,
                                          "linestyle": "solid" if y == 1 else (0, (4, 3)), "shrinkA": 0, "shrinkB": 0})
            axes.add_patch(FancyBboxPatch((x - 0.35, y - 0.16), 0.7, 0.32, boxstyle="round,pad=0.02", facecolor=SURFACE,
                                          edgecolor=style["colour"], linewidth=2, zorder=3))
            axes.text(x, y + 0.055, r["version"], ha="center", va="center", fontsize=9.5, fontweight="bold",
                      color=TEXT_PRIMARY, zorder=4)
            detail = "broken" if r["broken"] else f"{r['progress']:.2f} · {r['summary']['clears']}/5"
            axes.text(x, y - 0.075, detail, ha="center", va="center",
                      fontsize=8.5, color=TEXT_SECONDARY, zorder=4)
        else:
            axes.text(x, 0.25, "no new\nversion", ha="center", va="center", fontsize=8.5, color=TEXT_SECONDARY)
        if x:
            drops = sorted(r["dropped_by_check"].items(), key=lambda kv: -kv[1])
            lines = [f"{r['proposed']} proposed", f"{r['dropped']} dropped"] + [f"{c.replace('-name check', ' name')}: {n}" for c, n in drops[:4]]
            axes.text(x, -0.05, "\n".join(lines), ha="center", va="top", fontsize=8, color=TEXT_PRIMARY, linespacing=1.35)
    for y, text in ((1.0, "best\nversion"), (0.25, "rejected"), (-0.05, "edits")):
        axes.text(-0.55, y, text, ha="right", va="center" if y >= 0 else "top", fontsize=9, color=TEXT_SECONDARY)
    handles = [Line2D([], [], color=STYLE[d]["colour"], linewidth=2, label=STYLE[d]["label"])
               for d in ("baseline", "accepted", "rejected")]
    axes.legend(handles=handles, fontsize=9, frameon=False, loc="upper right", bbox_to_anchor=(1.0, 1.13), ncol=3)
    axes.set_xlim(-1.2, ROUNDS + 0.6)
    axes.set_ylim(-0.75, 1.5)
    axes.set_title(f"{game}: which versions were kept, and what happened to the proposed edits\n(box: mean progress · "
                   "Level 1 clears on seeds 1–5; broken = spoiled by a harness bug)", fontsize=12, color=TEXT_PRIMARY, loc="left")
    return _save(figure, out, f"{game}_lineage.png")


def figure_levels(data: dict[str, Any], out: str) -> str:
    figure, grid = plt.subplots(1, 3, figsize=(15, 3.9), facecolor=SURFACE, sharey=True)
    for axes, game in zip(grid, GAMES):
        _rounds_axis(axes)
        axes.set_xticks(range(0, ROUNDS + 1, 1))
        axes.tick_params(axis="x", labelsize=7.5)
        for r in data["games"][game]["rounds"]:
            if not r["version"]:
                _note(axes, r["round"], "no new version")
                continue
            two = r["summary"]["level2_reached"]
            axes.bar(r["round"], 5 - two, width=0.72, color=NEUTRAL, zorder=2, edgecolor=SURFACE, linewidth=1.5)
            if two:
                axes.bar(r["round"], two, bottom=5 - two, width=0.72, color=BLUE, zorder=2, edgecolor=SURFACE, linewidth=1.5)
                axes.text(r["round"], 5.08, str(two), ha="center", va="bottom", fontsize=8.5, color=TEXT_PRIMARY)
        axes.set_ylim(0, 5.6)
        axes.set_title(game, fontsize=11, fontweight="bold", color=TEXT_PRIMARY, loc="left")
    grid[0].set_ylabel("episodes (5 per round)", color=TEXT_SECONDARY)
    figure.legend(handles=[Patch(color=NEUTRAL, label="stayed on Level 1"),
                           Patch(color=BLUE, label="cleared Level 1 and reached Level 2")],
                  fontsize=9, frameon=False, loc="lower center", bbox_to_anchor=(0.5, -0.07), ncol=2)
    _title(figure, "No episode got past Level 2", "Highest level reached by the 5 episodes of each round (seeds 1–5). "
           "Number above a bar = episodes that reached Level 2.", y=1.06)
    figure.tight_layout()
    return _save(figure, out, "levels_per_round.png")


def figure_tokens(data: dict[str, Any], out: str) -> str:
    figure, grid = plt.subplots(1, 3, figsize=(15, 4.1), facecolor=SURFACE, sharey=True)
    for axes, game in zip(grid, GAMES):
        _rounds_axis(axes)
        axes.set_yscale("log")
        axes.tick_params(axis="x", labelsize=7.5)
        for r in data["games"][game]["rounds"]:
            if not r["version"]:
                _note(axes, r["round"], "no new version")
            elif not r["summary"]["tokens_per_level"]:
                _note(axes, r["round"], "no level cleared")
            else:
                style, value = STYLE[r["decision"]], r["summary"]["tokens_per_level"]
                axes.scatter([r["round"]], [value], s=75, marker=style["marker"], color=style["colour"],
                             edgecolors=SURFACE, linewidths=1.2, zorder=3)
                axes.annotate(f"{value / 1e6:.1f} M", (r["round"], value), textcoords="offset points", xytext=(0, 9),
                              ha="center", fontsize=8, color=TEXT_PRIMARY)
        axes.set_ylim(1e6, 2e7)
        axes.set_yticks([1e6, 2e6, 5e6, 1e7, 2e7], ["1 M", "2 M", "5 M", "10 M", "20 M"])
        axes.minorticks_off()
        axes.set_title(game, fontsize=11, fontweight="bold", color=TEXT_PRIMARY, loc="left")
    grid[0].set_ylabel("player tokens per level cleared (log scale)", color=TEXT_SECONDARY)
    figure.legend(handles=[Line2D([], [], color=STYLE[d]["colour"], marker=STYLE[d]["marker"], linestyle="", markersize=8,
                                  label=STYLE[d]["label"]) for d in ("baseline", "accepted", "rejected")],
                  fontsize=9, frameon=False, loc="lower center", bbox_to_anchor=(0.5, -0.07), ncol=3)
    _title(figure, "A cleared level still cost about 3 to 8 million tokens", "All player tokens of a round's 5 episodes ÷ levels they "
           "cleared. Every cleared level was Level 1.", y=1.06)
    figure.tight_layout()
    return _save(figure, out, "tokens_per_level.png")


def figure_actions(data: dict[str, Any], out: str) -> str:
    figure, grid = plt.subplots(2, 3, figsize=(15, 7.4), facecolor=SURFACE, sharex=True, sharey="row")
    rng = np.random.default_rng(5)
    for column, game in enumerate(GAMES):
        g = data["games"][game]
        for row, level in enumerate((1, 2)):
            axes = grid[row][column]
            _rounds_axis(axes, label=row == 1)
            axes.tick_params(axis="x", labelsize=7.5)
            for r in g["rounds"]:
                for e in r["episodes"]:
                    stats = e[f"level{level}"]
                    if not stats:
                        continue
                    cleared = level == 1 and e["cleared"]
                    x = r["round"] + rng.uniform(-0.2, 0.2)
                    y = e["clear_action"] if cleared else int(stats["actions"])
                    axes.scatter([x], [y], s=42 if cleared else 22, zorder=4 if cleared else 3, linewidths=1.1,
                                 facecolors=BLUE if cleared else "none", edgecolors=BLUE if cleared else "#8a8880")
            human = g["human"][level - 1]
            axes.axhline(human, color=GREEN, linewidth=1.5, zorder=2)
            axes.text({"ls20": 5.5, "ft09": 7, "vc33": 8}[game], human + (6 if level == 1 else 4), f"human {human}",
                      ha="center", va="bottom", fontsize=8,
                      color=TEXT_PRIMARY)
            if level == 1:
                axes.axhline(200, color=TEXT_SECONDARY, linewidth=1.1, linestyle=(0, (4, 3)), zorder=2)
                if column == 2:
                    axes.text(-0.6, 205, "#18's limit: 200", fontsize=8, color=TEXT_PRIMARY, va="bottom")
                axes.set_ylim(0, 420)
            else:
                axes.set_ylim(0, 260)
            axes.set_title(f"{game}, Level {level}", fontsize=10.5, fontweight="bold", color=TEXT_PRIMARY, loc="left")
    for row in (0, 1):
        grid[row][0].set_ylabel(f"moves on Level {row + 1}", color=TEXT_SECONDARY)
    figure.legend(handles=[Line2D([], [], marker="o", linestyle="", color=BLUE, markersize=7, label="cleared, at this move"),
                           Line2D([], [], marker="o", linestyle="", markerfacecolor="none", markeredgecolor="#8a8880",
                                  markersize=6, label="not cleared: moves spent"),
                           Line2D([], [], color=GREEN, linewidth=1.5, label="human baseline")],
                  fontsize=9, frameon=False, loc="lower center", bbox_to_anchor=(0.5, -0.035), ncol=3)
    _title(figure, "Most episodes spent far more moves than a human needs and still did not clear",
           "Moves per level, one circle per episode, evolution rounds (seeds 1–5).")
    figure.tight_layout(rect=(0, 0, 1, 0.95))
    return _save(figure, out, "actions_per_level.png")


def final_groups(g: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    """v0, then each different best version once with the rounds it stands for."""
    out = [("v0", "start", g["final"]["v0"])]
    for version in dict.fromkeys(g["labels"][f"best@r{r}"] for r in SNAPSHOTS):
        rounds = [str(r) for r in SNAPSHOTS if g["labels"][f"best@r{r}"] == version]
        out.append((version, "best at round " + ", ".join(rounds), g["final"][version]))
    return out + [(f"#18 {g['control']['harness']}", "control", g["control"])]


def figure_final(data: dict[str, Any], out: str) -> str:
    groups = {game: final_groups(data["games"][game]) for game in GAMES}
    figure, grid = plt.subplots(1, 3, figsize=(15, 4.7), facecolor=SURFACE, sharey=True,
                                gridspec_kw={"width_ratios": [len(groups[g]) for g in GAMES]})
    rng = np.random.default_rng(11)
    for axes, game in zip(grid, GAMES):
        _style(axes)
        for x, (version, _, item) in enumerate(groups[game]):
            colour = GREEN if x == 0 else ORANGE if x == len(groups[game]) - 1 else BLUE
            s = item["summary"]
            axes.scatter(x + rng.uniform(-0.16, 0.16, 5), [e["progress"] for e in item["episodes"]], s=24, color=colour,
                         alpha=0.45, linewidths=0, zorder=3)
            axes.plot([x - 0.27, x + 0.27], [s["progress"]] * 2, color=colour, linewidth=3.2, zorder=4, solid_capstyle="round")
            axes.text(x, 1.07, f"{s['progress']:.2f}\n{s['clears']}/5 cleared", ha="center", va="bottom", fontsize=9,
                      color=TEXT_PRIMARY, linespacing=1.3)
        axes.set_xticks(range(len(groups[game])), [f"{v}\n{t.replace('round 5, 10, 15', 'round' + chr(10) + '5, 10, 15')}"
                                                   for v, t, _ in groups[game]], fontsize=8.5, color=TEXT_PRIMARY)
        axes.set_xlim(-0.6, len(groups[game]) - 0.4)
        axes.set_ylim(-0.05, 1.3)
        axes.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
        axes.set_title(game, fontsize=11, fontweight="bold", color=TEXT_PRIMARY, loc="left")
    grid[0].set_ylabel("progress (1 = Level 1 cleared)", color=TEXT_SECONDARY)
    figure.legend(handles=[Line2D([], [], color=c, linewidth=3.2, label=t) for c, t in
                           ((GREEN, "#23's starting harness"), (BLUE, "#23's evolved versions"), (ORANGE, "#18's final harness"))],
                  fontsize=9, frameon=False, loc="lower center", bbox_to_anchor=(0.5, -0.08), ncol=3)
    _title(figure, "New seeds: ft09 and vc33 ended better than they started, but behind #18",
           "Final check and control, seeds 6–10, 400 moves. Dot = one episode, bar = mean.", y=1.06)
    figure.tight_layout()
    return _save(figure, out, "final_check.png")


def figure_vs18(data: dict[str, Any], out: str) -> str:
    figure, grid = plt.subplots(1, 3, figsize=(15, 4), facecolor=SURFACE, sharey=True)
    for axes, game in zip(grid, GAMES):
        g = data["games"][game]
        _rounds_axis(axes)
        axes.tick_params(axis="x", labelsize=7.5)
        new = [(r["round"], r["parent_progress"]) for r in g["rounds"]]
        for points, colour, name in ((g["issue18_best"], ORANGE, "#18"), (new, BLUE, "#23")):
            xs, ys = [p[0] for p in points], [p[1] for p in points]
            axes.step(xs, ys, where="post", color=colour, linewidth=2, zorder=3)
            axes.scatter([xs[-1]], [ys[-1]], s=45, color=colour, zorder=4, edgecolors=SURFACE, linewidths=1.2)
            below = game == "ls20" and name == "#18"
            axes.annotate(f"{name}: {ys[-1]:.2f}", (xs[-1], ys[-1]), textcoords="offset points",
                          xytext=(0, -15 if below else 8), ha="right" if name == "#23" else "center", fontsize=9,
                          color=TEXT_PRIMARY)
        axes.set_ylim(-0.05, 1.15)
        axes.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
        axes.set_title(game, fontsize=11, fontweight="bold", color=TEXT_PRIMARY, loc="left")
    grid[0].set_ylabel("progress of the best version so far", color=TEXT_SECONDARY)
    figure.legend(handles=[Line2D([], [], color=c, linewidth=2, label=t) for c, t in
                           ((ORANGE, "#18: 10 rounds, 200 moves, episode ends at the clear"),
                            (BLUE, "#23: 15 rounds, 400 moves, plays on past Level 1"))],
                  fontsize=9, frameon=False, loc="lower center", bbox_to_anchor=(0.5, -0.08), ncol=2)
    _title(figure, "#18 reached a full Level 1 clear on ft09 and vc33; #23 did not",
           "Level 1 progress on seeds 1–5. The two runs differ in move budget, cost scale and when an episode ends.", y=1.06)
    figure.tight_layout()
    return _save(figure, out, "vs_issue18.png")


def figure_goal(data: dict[str, Any], out: str) -> str:
    figure, axes = plt.subplots(figsize=(10.5, 4.6), facecolor=SURFACE)
    _rounds_axis(axes)
    for game, colour in zip(GAMES, (BLUE, ORANGE, GREEN)):
        rows = [(r["round"], 100 * r["bar_goal_share"]) for r in data["games"][game]["rounds"]
                if r["version"] and not r["broken"]]
        axes.plot([x for x, _ in rows], [y for _, y in rows], color=colour, linewidth=2, marker="o", markersize=6,
                  markeredgecolor=SURFACE, zorder=3)
        axes.annotate(f"{game} {rows[-1][1]:.0f} %", rows[-1], textcoords="offset points", xytext=(9, 0), va="center",
                      fontsize=9.5, color=TEXT_PRIMARY)
    axes.set_ylim(-3, 100)
    axes.set_xlim(-0.7, ROUNDS + 2.2)
    axes.set_ylabel("% of turns", color=TEXT_SECONDARY)
    _title(figure, "vc33's player chased the wrong goal more as its harness evolved",
           "Share of turns that name filling the bar as something to do. The bar only counts moves; when it is full the "
           "game is lost.\nText search, so approximate. ft09's two broken versions are left out.", y=1.04)
    figure.tight_layout(rect=(0, 0, 1, 0.94))
    return _save(figure, out, "wrong_goal.png")


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------

END = {"budget_wall_clock": "time limit", "budget_actions": "400 moves", "game_won": "won"}


def _n(value: Any) -> str:
    return "—" if value is None else f"{value:,.0f}"


def _ends(ends: dict[str, int]) -> str:
    return ", ".join(f"{END.get(k, k)} {n}" for k, n in sorted(ends.items(), key=lambda kv: -kv[1]))


def _list(values: list[int]) -> str:
    return ", ".join(str(v) for v in values) or "—"


def markdown(data: dict[str, Any]) -> str:
    out = ["# Issue #23: tables", "", "Generated by `python -m analysis.issue23_report`. Progress 1 = Level 1 cleared "
           "(no episode cleared Level 2, so no score is above 1).", ""]
    for game in GAMES:
        g = data["games"][game]
        out += [f"## {game}", "", "### Per round (seeds 1–5)", "",
                "| round | version | progress | cost | gate score | decision | Level 1 clears (at move) | moves on Level 2 "
                "| tokens per level cleared | tokens per episode | episodes ended by | edits proposed / dropped | wall h |",
                "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in g["rounds"]:
            edits = f"{r['proposed']} / {r['dropped']}" if r["round"] else "—"
            if not r["version"]:
                out.append(f"| {r['round']} | — | — | — | — | no new version | — | — | — | — | — | {edits} | {r['wall_h']} |")
                continue
            s = r["summary"]
            out.append(f"| {r['round']} | {r['version']}{' (broken)' if r['broken'] else ''} | {r['progress']:.4f} | "
                       f"{r['cost']:.4f} | {r['gate']:.4f} | {r['decision']} | {s['clears']}/5"
                       f"{' (' + _list(s['clear_actions']) + ')' if s['clears'] else ''} | {_list(s['level2_actions'])} | "
                       f"{_n(s['tokens_per_level'])} | {_n(s['tokens_per_episode'])} | {_ends(s['ends'])} | {edits} | {r['wall_h']} |")
        out += ["", "### Per block of five rounds", "",
                "| rounds | best before → after | versions played | accepted | Level 1 clears | tokens per level cleared "
                "| player tokens | Meta LLM tokens | edits proposed | dropped (by check) | wall h |",
                "|---|---|---|---|---|---|---|---|---|---|---|"]
        for name, b in g["blocks"].items():
            drops = ", ".join(f"{k} {v}" for k, v in sorted(b["dropped_by_check"].items(), key=lambda kv: -kv[1]))
            out.append(f"| {name} | {b['best_before'][0]} ({b['best_before'][1]:.2f}) → {b['best_after'][0]} "
                       f"({b['best_after'][1]:.2f}) | {b['played']} | {b['accepted']} | {b['levels_cleared']}/{b['episodes']} | "
                       f"{_n(b['tokens_per_level'])} | {_n(b['tokens'])} | {_n(b['meta_tokens'])} | {b['proposed']} | "
                       f"{b['dropped']} ({drops}) | {b['wall_h']} |")
        t, s = g["total"], g["stuck"]
        out += ["", f"- **All {t['n']} evolution episodes:** Level 1 cleared {t['clears']}, Level 2 reached "
                f"{t['level2_reached']}, cleared {t['level2_cleared']}. Ended by: {_ends(t['ends'])}. {_n(t['player_tokens'])} "
                f"player tokens, {_n(t['meta_tokens'])} Meta LLM tokens, {t['wall_h']} h of stages.",
                f"- **Getting stuck** ({s['episodes']} episodes without a clear, broken versions left out): the best position "
                f"came {s['after_best_median']:.0f} moves before the end (median), so {s['after_best_share']:.0%} of the moves "
                f"brought nothing. {s['no_move_share_median']:.0%} of a median episode's turns made no move. Of "
                f"{s['used_all_actions']} episodes that used all 400 moves, {s['used_all_actions_cleared']} cleared Level 1.", ""]
    out += ["## Final check and control (seeds 6–10, 400 moves)", "",
            "| game | harness | progress (min–max) | Level 1 clears (at move) | Level 1 efficiency | tokens per clear | "
            "tokens per episode | Level 2: moves | Level 2: turns | Level 2: game overs | ended by |",
            "|---|---|---|---|---|---|---|---|---|---|---|"]
    for game in GAMES:
        for version, label, item in final_groups(data["games"][game]):
            s = item["summary"]
            out.append(f"| {game} | {version} ({label}) | {s['progress']:.4f} ({s['min']:.2f}–{s['max']:.2f}) | {s['clears']}/5"
                       f"{' (' + _list(s['clear_actions']) + ')' if s['clears'] else ''} | {s['efficiency_l1']:.3f} | "
                       f"{_n(s['tokens_per_clear'])} | {_n(s['tokens_per_episode'])} | {_list(s['level2_actions'])} | "
                       f"{_list(s['level2_turns'])} | {_list(s['level2_game_overs'])} | {_ends(s['ends'])} |")
    out += ["", "Tokens per clear = tokens up to each Level 1 clear (the whole episode if there is none) ÷ clears. "
            "Efficiency = min(1, human moves ÷ player moves)², 0 without a clear.", "",
            "## Control: #18's harnesses at 200 and at 400 moves (seeds 6–10)", "",
            "| game | harness | #18: 200 moves, stops at the clear | #23: 400 moves, plays on |", "|---|---|---|---|"]
    for game in GAMES:
        g = data["games"][game]
        a, b = g["control_18"], g["control"]["summary"]
        out.append(f"| {game} | {g['control']['harness']} | {a['progress']:.3f}, {a['clears']}/{a['n']} "
                   f"({_list(a['clear_actions'])}), {_n(a['tokens_per_clear'])} tokens per clear | {b['progress']:.3f}, "
                   f"{b['clears']}/5 ({_list(b['clear_actions'])}), {_n(b['tokens_per_clear'])} tokens per clear |")
    out += ["", "## #18 and #23 at rounds 5 and 10 (seeds 1–5, Level 1 only)", "",
            "The runs differ in move budget (200 / 400), cost scale and when an episode ends.", "",
            "| game | round | #18: best version, progress, clears, tokens per clear | #23: best version, progress, clears, "
            "tokens per clear |", "|---|---|---|---|"]
    for game in GAMES:
        g = data["games"][game]
        by_version = {r["version"]: r for r in g["rounds"] if r["version"]}
        for r in (5, 10, 15):
            new = by_version[g["snapshots"][f"best@r{r}"]]
            old = g["issue18"].get(f"best@r{r}")
            left = (f"{old['version']}, {old['progress']:.2f}, {old['clears']}/5, {_n(old['tokens_per_clear'])}" if old
                    else "— (10 rounds only)")
            out.append(f"| {game} | {r} | {left} | {new['version']}, {new['progress']:.2f}, {new['summary']['clears']}/5, "
                       f"{_n(new['summary']['tokens_per_clear'])} |")
    out += ["", "## Every Level 1 clear of #23's harnesses", "",
            "| game | played in | version | seed | at move | after 200? | tokens to the clear | turns to the clear "
            "| efficiency | then on Level 2: moves / turns | ended by |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for c in data["clears"]:
        out.append(f"| {c['game']} | {c['where']} | {c['version']} | {c['seed']} | {c['action']} | "
                   f"{'**yes**' if c['action'] > 200 else 'no'} | {_n(c['tokens'])} | {c['turns']} | {c['efficiency']:.3f} | "
                   f"{c['level2_actions']} / {c['level2_turns']} | {END.get(c['end'], c['end'])} |")
    out += ["", "## The cut 500-move attempt (job 76555, v0, stopped after 2 h 47 min)", "",
            "| game | moves when cut (seeds 1–5) | Level 1 cleared at move | Level 2 cleared |", "|---|---|---|---|"]
    for game in GAMES:
        cut = data["games"][game]["cut_500"]
        out.append(f"| {game} | {_list([c['actions'] for c in cut])} | "
                   f"{', '.join('seed {seed}: {clear_action}'.format(**c) for c in cut if c['clear_action']) or 'none'} | "
                   f"{sum(c['highest_done'] >= 2 for c in cut)} |")
    out += ["", "## Turns that name filling the bar as something to do (text search, approximate)", "",
            "| game | " + " | ".join(f"r{r}" for r in range(ROUNDS + 1)) + " |", "|---" * (ROUNDS + 2) + "|"]
    for game in GAMES:
        cells = [f"{r['bar_goal_share']:.0%}" + ("*" if r["broken"] else "") if r["version"] else "—"
                 for r in data["games"][game]["rounds"]]
        out.append(f"| {game} | " + " | ".join(cells) + " |")
    out += ["", "\\* broken by the harness bug.", ""]
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", default="runs")
    parser.add_argument("--out", default=os.path.join("results", "issue23"))
    args = parser.parse_args()
    data = build(args.runs)
    figures = os.path.join(args.out, "figures")
    os.makedirs(figures, exist_ok=True)
    with open(os.path.join(args.out, "report.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=1, ensure_ascii=False)
    with open(os.path.join(args.out, "tables.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(markdown(data))
    paths = [figure_progress(data, figures), *(figure_lineage(game, data, figures) for game in GAMES),
             figure_levels(data, figures), figure_tokens(data, figures), figure_actions(data, figures),
             figure_final(data, figures), figure_vs18(data, figures), figure_goal(data, figures)]
    print("wrote", os.path.join(args.out, "report.json"), "and tables.md")
    for path in paths:
        print("wrote", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
