"""Issue #25, final report: figures and tables from the three 15-round runs with
Fix F (ls20, ft09, vc33; 400 actions, 4 h per episode), the final check on
seeds 6-10, and #23's numbers for the comparison. No model, no play.

    python -m analysis.issue25_report [--runs runs] [--out results/issue25]

Writes report.json, tables.md and figures/ under --out. Run it from the repo
root: the archives hold trajectory paths that start with "runs/". It reads
- runs/<game>-v10           archive.json, trajectories, harnesses, reports;
- runs/final_check_v10      the final check;
- results/issue23/report.json   #23's own report numbers (analysis/issue23_report.py);
- results/issue25/replay/table.json  the offline replay before the run.

What an episode row, a clear and "tokens per level cleared" mean is #23's
code (analysis/issue23_report.py), so the two runs are counted the same way.
"""

from __future__ import annotations

import argparse
import ast
import glob
import json
import os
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

from analysis import issue23_report as old
from analysis import issue25_f3
from analysis.evolution import _save
from analysis.figures import GRID, SURFACE, TEXT_PRIMARY, TEXT_SECONDARY, _style
from evolve import level_split
from evolve.harness import load_harness

GAMES, ROUNDS, SNAPSHOTS, BLOCKS = old.GAMES, old.ROUNDS, old.SNAPSHOTS, old.BLOCKS
BLUE, ORANGE, GREEN, NEUTRAL = old.BLUE, old.ORANGE, old.GREEN, old.NEUTRAL
PALE, DARK = "#9ec5f4", "#256abf"  # two steps of analysis.figures.SEQUENTIAL: how far an episode got
TIME_LIMIT_23 = 13200


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------


def clear_times(path: str) -> dict[str, Any]:
    """#23's scan of a trajectory, plus the episode's own clock at each
    level's first clear (the sum of the turns' wall times)."""
    out = old.scan(path)
    clock, best, times = 0.0, 0, {}
    for record in old._lines(path):
        if record.get("type") != "tool_call":
            continue
        clock += float(record.get("wall_time_s") or 0)
        peak = max([int(a.get("levels_completed") or 0) for a in record.get("actions") or []],
                   default=int(record.get("levels_completed") or 0))
        for level in range(best + 1, peak + 1):
            times[str(level)] = round(clock)
        best = max(best, peak)
    out["clear_s"] = times
    return out


def calls_between(skills: dict[str, str]) -> dict[str, list[str]]:
    """Which skill calls which, from the code."""
    out = {}
    for name, source in sorted(skills.items()):
        called = {n.func.id for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        out[name] = sorted((called & set(skills)) - {name})
    return out


def meta_edits(root: str) -> list[dict[str, Any]]:
    """Every edit the Meta LLM wrote, in every attempt of every round."""
    out = []
    for number in range(1, ROUNDS + 1):
        folder = os.path.join(root, "reports", f"round_{number}")
        path = next((p for p in (os.path.join(folder, n) for n in ("validation.json", "attempts.json"))
                     if os.path.exists(p)), None)
        if path is None:
            raise SystemExit(f"{folder}: no validation.json or attempts.json; not fetched?")
        data = old._json(path)
        for i, attempt in enumerate(data["attempts"] if isinstance(data, dict) else data, 1):
            for edit in (attempt.get("meta") or {}).get("edits") or []:
                kind = ("archive import" if edit.get("from_archive") else
                        "compose" if edit.get("op") == "compose" else f"{edit.get('op')} {edit.get('target')}")
                out.append({"round": number, "attempt": i, "kind": kind, "name": edit.get("name"),
                            "from_archive": edit.get("from_archive"), "rationale": edit.get("rationale") or ""})
    return out


def f3_of(job: tuple[str, str]) -> tuple[str, dict[str, Any]]:
    """F3 after the last round: the final parent's skills, and every skill
    tested as before the run (analysis/issue25_f3.py)."""
    game, root = job
    archive = old._json(os.path.join(root, "archive.json"))
    parent = load_harness(archive["rounds"][-1]["parent_after"], os.path.join(root, "harnesses"))
    ids = level_split.parent_ids(parent)
    own = level_split.build(level_split.episodes_of(archive["versions"]), list(ids))
    return game, {"parent": parent.version, "ids": ids, "own": own, "tests": issue25_f3.rows_of(archive["versions"])}


def load(runs: str) -> dict[str, Any]:
    data: dict[str, Any] = {}
    paths: list[str] = []
    for game in GAMES:
        root = os.path.join(runs, f"{game}-v10")
        archive = old._json(os.path.join(root, "archive.json"))
        done = max(r["round"] for r in archive["rounds"])
        if done != ROUNDS:
            raise SystemExit(f"{game}: round {done} of {ROUNDS}; the run is not finished or not fetched")
        final: dict[str, list[dict[str, Any]]] = {}
        folder = os.path.join(runs, "final_check_v10", game)
        labels = {x["label"]: x["version"] for x in old._json(os.path.join(folder, "manifest.json"))["labels"]}
        for path in sorted(glob.glob(os.path.join(folder, "reports", "round_*", "episodes.json"))):
            for e in old._json(path):
                final.setdefault(e["version"], []).append(e)
        for label, version in labels.items():
            if len(final.get(version, [])) != 5:
                raise SystemExit(f"{game}: the final check of {label} = {version} has {len(final.get(version, []))}/5 episodes")
            if label != "v0" and archive["snapshots"][label]["version"] != version:
                raise SystemExit(f"{game}: {label} is {archive['snapshots'][label]['version']} in the run, {version} in the check")
        data[game] = {"root": root, "archive": archive, "final": final, "labels": labels, "meta": meta_edits(root)}
        episodes = [e for v in archive["versions"] for e in v["episodes"]] + [e for v in final.values() for e in v]
        paths += [old.local(e["trajectory"], runs) for e in episodes]
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        f3 = pool.map(f3_of, [(g, data[g]["root"]) for g in GAMES])
        data["scans"] = {s["path"]: s for s in pool.map(clear_times, list(dict.fromkeys(paths)), chunksize=4)}
        data["f3"] = dict(f3)
    return data


# ---------------------------------------------------------------------------
# The numbers
# ---------------------------------------------------------------------------


def up_to(rounds: list[dict[str, Any]], last: int) -> dict[str, Any]:
    """The issue's comparison measures over rounds 0..last, the same way for
    #23's and #25's rounds."""
    mine = [r for r in rounds if r["round"] <= last]
    rows = [e for r in mine for e in r["episodes"]]
    levels, tokens = sum(e["levels_completed"] for e in rows), sum(e["tokens"] for e in rows)
    proposed, dropped = (sum(r[k] for r in mine) for k in ("proposed", "dropped"))
    return {"episodes": len(rows), "highest_level": max(e["highest_level"] for e in rows),
            "levels_per_episode": round(levels / len(rows), 3), "level1_clears": sum(e["cleared"] for e in rows),
            "level2_clears": sum(e["levels_completed"] >= 2 for e in rows),
            "tokens_per_level": round(tokens / levels) if levels else None,
            "no_child": sum(not r["version"] for r in mine), "proposed": proposed, "dropped": dropped,
            "best": [mine[-1]["parent_after"], mine[-1]["parent_progress"]]}


def build(runs: str) -> dict[str, Any]:
    raw = load(runs)
    scans = raw["scans"]
    before = old._json(os.path.join("results", "issue23", "report.json"))["games"]
    out: dict[str, Any] = {"games": {}}

    def rows_of(episodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        rows = []
        for e in episodes:
            s = scans[old.local(e["trajectory"], runs)]
            steps = {str(c["level"]): c["step"] for c in e.get("level_clears") or []}
            if set(steps) != set(s["clear_s"]):
                raise SystemExit(f"{s['path']}: clears {steps} in the record, {s['clear_s']} in the trajectory")
            rows.append(old.episode_row(e, s) | {"clear_steps": steps, "clear_s": s["clear_s"], "level3": (e.get("per_level") or {}).get("3")})
        return sorted(rows, key=lambda r: r["seed"])

    for game in GAMES:
        g = raw[game]
        archive = g["archive"]
        versions = {v["version"]: v for v in archive["versions"]}
        rounds = []
        for entry in archive["rounds"]:
            v = versions.get(entry.get("child"))
            m = entry.get("measures") or {}
            edits, fix = m.get("edits") or {}, m.get("fix_f") or {}
            rows = rows_of(v["episodes"]) if v else []
            skills = load_harness(entry["child"], os.path.join(g["root"], "harnesses")).skills if v else {}
            by_type = {k: fix.get(f"edits_{k}_by_type") or {} for k in ("proposed", "dropped", "passed")}
            rounds.append({
                "round": entry["round"], "version": entry.get("child"), "decision": entry["decision"],
                "parent_after": entry["parent_after"], "parent_progress": versions[entry["parent_after"]]["score_mean"],
                "progress": v["score_mean"] if v else None, "cost": v["cost_mean"] if v else None,
                "gate": v["gate_mean"] if v else None, "reason": ((v or {}).get("gate") or {}).get("reason"),
                "episodes": rows, "summary": old.group(rows) if rows else None,
                "player_tokens": int(m.get("player_tokens") or 0), "meta_tokens": int(m.get("meta_tokens") or 0),
                "wall_h": round(float(m.get("wall_s") or 0) / 3600, 2),
                "proposed": int(edits.get("proposed") or 0), "dropped": int(edits.get("dropped") or 0),
                "dropped_by_check": edits.get("dropped_by_check") or {}, "by_type": by_type,
                "compose_check": fix.get("compose_check") or {}, "section_chars": fix.get("section_chars") or {},
                "meta_input_chars": (m.get("meta_input") or {}).get("chars"),
                "edits": [f"{x['what']} ({x['source']})" for x in (v or {}).get("edits_accepted") or []],
                "skills": sorted(skills), "skill_calls_skill": {k: c for k, c in calls_between(skills).items() if c},
                "composed": (v or {}).get("composed") or {},
                "time_limit_at": [e["actions"] for e in rows if e["end"] == "budget_wall_clock"],
            })
        blocks = {}
        for first, last in BLOCKS:
            block = [r for r in rounds if first <= r["round"] <= last]
            eps = [e for r in block for e in r["episodes"]]
            drops: Counter = Counter()
            for r in block:
                drops.update(r["dropped_by_check"])
            levels, tokens = sum(e["levels_completed"] for e in eps), sum(e["tokens"] for e in eps)
            blocks[f"{first}–{last}"] = {
                "best_before": [rounds[first - 1]["parent_after"], rounds[first - 1]["parent_progress"]],
                "best_after": [rounds[last]["parent_after"], rounds[last]["parent_progress"]],
                "played": sum(bool(r["version"]) for r in block), "accepted": sum(r["decision"] == "accepted" for r in block),
                "episodes": len(eps), "level1_clears": sum(e["cleared"] for e in eps),
                "level2_clears": sum(e["levels_completed"] >= 2 for e in eps), "tokens": tokens,
                "tokens_per_level": round(tokens / levels) if levels else None,
                "meta_tokens": sum(r["meta_tokens"] for r in block), "wall_h": round(sum(r["wall_h"] for r in block), 1),
                "proposed": sum(r["proposed"] for r in block), "dropped": sum(r["dropped"] for r in block),
                "dropped_by_check": dict(drops)}
        played = [e for r in rounds for e in r["episodes"]]
        final = {v: {"episodes": rows_of(e)} for v, e in g["final"].items()}
        for item in final.values():
            item["summary"] = old.group(item["episodes"])
        parent = load_harness(rounds[-1]["parent_after"], os.path.join(g["root"], "harnesses"))
        types = {k: dict(sum((Counter(r["by_type"][k]) for r in rounds), Counter())) for k in ("proposed", "dropped", "passed")}
        out["games"][game] = {
            "human": archive["versions"][0]["episodes"][0]["human_baselines"],
            "rounds": rounds, "blocks": blocks, "snapshots": {k: v["version"] for k, v in archive["snapshots"].items()},
            "total": old.group(played) | {
                "player_tokens": sum(r["player_tokens"] for r in rounds), "meta_tokens": sum(r["meta_tokens"] for r in rounds),
                "wall_h": round(sum(r["wall_h"] for r in rounds), 1)},
            "final": final, "labels": g["labels"], "edits_by_type": types,
            "dropped_by_check": dict(sum((Counter(r["dropped_by_check"]) for r in rounds), Counter())),
            "meta_edits": g["meta"], "meta_by_kind": dict(Counter(e["kind"] for e in g["meta"])),
            "parent": {"version": parent.version, "calls": calls_between(parent.skills), "strategy": parent.prompts.get("strategy")},
            "f3": raw["f3"][game],
            "vs23": {str(r): {"#23": up_to(before[game]["rounds"], r), "#25": up_to(rounds, r)} for r in SNAPSHOTS},
            "final23": {v: {"summary": x["summary"], "episodes": x["episodes"]} for v, x in before[game]["final"].items()},
            "labels23": before[game]["labels"],
            "best23": [[r["round"], r["parent_progress"]] for r in before[game]["rounds"]],
            "total23": before[game]["total"],
        }
    out["replay"] = old._json(os.path.join("results", "issue25", "replay", "table.json"))
    out["clears"] = clears_list(out)
    return out


def clears_list(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Every episode that cleared a level, in play order."""
    out = []
    for game in GAMES:
        g = data["games"][game]
        sets = [(f"round {r['round']}", r["version"], r["episodes"]) for r in g["rounds"] if r["episodes"]]
        sets += [("final check", v, x["episodes"]) for v, x in g["final"].items()]
        out += [{"game": game, "where": where, "version": version, "seed": e["seed"], "steps": e["clear_steps"],
                 "seconds": e["clear_s"], "tokens": e["clear_tokens"], "levels": e["levels_completed"], "actions": e["actions"],
                 "end": e["end"]} for where, version, rows in sets for e in rows if e["cleared"]]
    return out


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------


def _tags(r: dict[str, Any]) -> list[str]:
    """How this round's played version used Fix F."""
    passed = r["by_type"]["passed"] if r["version"] else {}
    return [k for k in ("archive import", "compose") if passed.get(k)]


def figure_progress(data: dict[str, Any], out: str) -> str:
    figure, grid = plt.subplots(3, 1, figsize=(12, 11), facecolor=SURFACE, sharex=True,
                                gridspec_kw={"height_ratios": [1, 1, 1.5]})
    rng = np.random.default_rng(25)
    for axes, game in zip(grid, GAMES):
        old._rounds_axis(axes, label=game == GAMES[-1])
        rounds = data["games"][game]["rounds"]
        top = max(1.0, *(e["progress"] for r in rounds for e in r["episodes"]))
        axes.step([r["round"] for r in rounds], [r["parent_progress"] for r in rounds], where="post",
                  color=TEXT_PRIMARY, linewidth=1.6, zorder=2)
        for r in rounds:
            x, style = r["round"], old.STYLE[r["decision"]]
            if not r["version"]:
                old._note(axes, x, "no new version")
                continue
            eps = r["episodes"]
            axes.scatter(x + rng.uniform(-0.18, 0.18, len(eps)), [e["progress"] for e in eps], s=16,
                         color=style["colour"], alpha=0.45, zorder=3, linewidths=0)
            axes.scatter([x], [r["progress"]], s=85, marker=style["marker"], color=style["colour"], edgecolors=SURFACE,
                         linewidths=1.5, zorder=4)
            label = r["version"] + (f"\n{r['summary']['clears']}/5" if r["summary"]["clears"] else "")
            axes.text(x, top + 0.06, "\n".join([label, *_tags(r)]), ha="center", va="bottom", fontsize=8,
                      color=TEXT_PRIMARY, linespacing=1.15)
        axes.set_ylim(-0.05, top + 0.36)
        axes.set_yticks([i / 4 for i in range(int(top * 4) + 1)] if top <= 1 else [0, 0.5, 1, 1.5, 2])
        axes.set_ylabel("progress", color=TEXT_SECONDARY)
        axes.set_title(game, fontsize=11, fontweight="bold", color=TEXT_PRIMARY, loc="left")
    handles = [Line2D([], [], color=old.STYLE[d]["colour"], marker=old.STYLE[d]["marker"], linestyle="", markersize=8,
                      label=old.STYLE[d]["label"]) for d in ("baseline", "accepted", "rejected")]
    handles += [Line2D([], [], color=TEXT_SECONDARY, marker="o", linestyle="", markersize=4, alpha=0.6, label="one episode"),
                Line2D([], [], color=TEXT_PRIMARY, linewidth=1.6, label="best version so far")]
    figure.legend(handles=handles, fontsize=9, frameon=False, loc="lower center", bbox_to_anchor=(0.5, -0.025), ncol=5)
    old._title(figure, "vc33 jumped in round 5; ft09 crept up; ls20 never beat its start",
               "Progress of each round's new version on seeds 1–5 (large mark = mean). 1 = Level 1 cleared, 2 = Level 2 cleared too. "
               "n/5 = episodes that cleared Level 1.")
    figure.tight_layout(rect=(0, 0, 1, 0.965))
    return _save(figure, out, "progress_per_round.png")


def figure_levels(data: dict[str, Any], out: str) -> str:
    figure, grid = plt.subplots(1, 3, figsize=(15, 3.9), facecolor=SURFACE, sharey=True)
    for axes, game in zip(grid, GAMES):
        old._rounds_axis(axes)
        axes.tick_params(axis="x", labelsize=7.5)
        for r in data["games"][game]["rounds"]:
            if not r["version"]:
                old._note(axes, r["round"], "no new version")
                continue
            two = r["summary"]["level2_cleared"]
            one = r["summary"]["clears"] - two
            base = 0
            for height, colour in ((5 - one - two, NEUTRAL), (one, PALE), (two, DARK)):
                if height:
                    axes.bar(r["round"], height, bottom=base, width=0.72, color=colour, zorder=2, edgecolor=SURFACE, linewidth=1.5)
                base += height
            if one + two:
                axes.text(r["round"], 5.08, f"{one + two}" + (f" ({two})" if two else ""), ha="center", va="bottom",
                          fontsize=8.5, color=TEXT_PRIMARY)
        axes.set_ylim(0, 5.6)
        axes.set_title(game, fontsize=11, fontweight="bold", color=TEXT_PRIMARY, loc="left")
    grid[0].set_ylabel("episodes (5 per round)", color=TEXT_SECONDARY)
    figure.legend(handles=[Patch(color=NEUTRAL, label="cleared no level"), Patch(color=PALE, label="cleared Level 1"),
                           Patch(color=DARK, label="cleared Levels 1 and 2")],
                  fontsize=9, frameon=False, loc="lower center", bbox_to_anchor=(0.5, -0.07), ncol=3)
    old._title(figure, "Only vc33 cleared levels regularly", "Levels cleared by the 5 episodes of each round (seeds 1–5). "
               "Number above a bar = episodes that cleared Level 1 (in brackets: Level 2 too).", y=1.06)
    figure.tight_layout()
    return _save(figure, out, "levels_per_round.png")


def final_groups(g: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    """(run, version, numbers): v0 and the final best version of each run, and
    #25's best version at round 5 or 10 where it is another one."""
    best = g["labels"]["best@r15"]
    ours = ["v0", *dict.fromkeys(g["labels"][f"best@r{r}"] for r in SNAPSHOTS)]
    theirs = ["v0", g["labels23"]["best@r15"]]
    return ([("#23", v, g["final23"][v]) for v in dict.fromkeys(theirs)]
            + [("#25", v, g["final"][v]) for v in dict.fromkeys(ours) if v in g["final"]] if best else [])


def figure_final(data: dict[str, Any], out: str) -> str:
    groups = {game: final_groups(data["games"][game]) for game in GAMES}
    figure, grid = plt.subplots(1, 3, figsize=(15, 4.9), facecolor=SURFACE, sharey=True,
                                gridspec_kw={"width_ratios": [len(groups[g]) for g in GAMES]})
    rng = np.random.default_rng(11)
    for axes, game in zip(grid, GAMES):
        _style(axes)
        g, names = data["games"][game], []
        for x, (run, version, item) in enumerate(groups[game]):
            colour, s = (ORANGE if run == "#23" else BLUE), item["summary"]
            axes.scatter(x + rng.uniform(-0.16, 0.16, 5), [e["progress"] for e in item["episodes"]], s=24, color=colour,
                         alpha=0.45, linewidths=0, zorder=3)
            axes.plot([x - 0.27, x + 0.27], [s["progress"]] * 2, color=colour, linewidth=3.2, zorder=4, solid_capstyle="round")
            axes.text(x, 2.1, f"{s['progress']:.2f}\nL1 {s['clears']}/5\nL2 {s['level2_cleared']}/5", ha="center", va="bottom",
                      fontsize=9, color=TEXT_PRIMARY, linespacing=1.3)
            last = (g["labels23"] if run == "#23" else g["labels"])["best@r15"]
            names.append(f"{run}\n{version}\n" + ("start" if version == "v0" else "") + (" + best" if version == last == "v0" else
                         "final best" if version == last else "" if version == "v0" else "earlier best"))
        axes.set_xticks(range(len(names)), names, fontsize=8.5, color=TEXT_PRIMARY)
        axes.set_xlim(-0.6, len(names) - 0.4)
        axes.set_ylim(-0.05, 2.65)
        axes.set_yticks([0, 0.5, 1.0, 1.5, 2.0])
        axes.set_title(game, fontsize=11, fontweight="bold", color=TEXT_PRIMARY, loc="left")
    grid[0].set_ylabel("progress (1 = Level 1 cleared, 2 = Level 2 too)", color=TEXT_SECONDARY)
    figure.legend(handles=[Line2D([], [], color=c, linewidth=3.2, label=t) for c, t in
                           ((ORANGE, "#23 (3 h 40 min per episode)"), (BLUE, "#25, with Fix F (4 h per episode)"))],
                  fontsize=9, frameon=False, loc="lower center", bbox_to_anchor=(0.5, -0.08), ncol=2)
    old._title(figure, "New seeds: vc33's v5 cleared Level 1 every time",
               "Final check, seeds 6–10, 400 moves. Dot = one episode, bar = mean, L1 / L2 = episodes that cleared the level.", y=1.06)
    figure.tight_layout()
    return _save(figure, out, "final_check.png")


def figure_vs23(data: dict[str, Any], out: str) -> str:
    figure, grid = plt.subplots(1, 3, figsize=(15, 4), facecolor=SURFACE, sharey=True)
    for axes, game in zip(grid, GAMES):
        g = data["games"][game]
        old._rounds_axis(axes)
        axes.tick_params(axis="x", labelsize=7.5)
        lines = [(g["best23"], ORANGE, "#23"), ([[r["round"], r["parent_progress"]] for r in g["rounds"]], BLUE, "#25")]
        high = max(lines, key=lambda item: item[0][-1][1])[2]
        apart = abs(lines[0][0][-1][1] - lines[1][0][-1][1]) > 0.3
        for points, colour, name in lines:
            xs, ys = [p[0] for p in points], [p[1] for p in points]
            axes.step(xs, ys, where="post", color=colour, linewidth=2, zorder=3)
            axes.scatter([xs[-1]], [ys[-1]], s=45, color=colour, zorder=4, edgecolors=SURFACE, linewidths=1.2)
            axes.annotate(f"{name}: {ys[-1]:.2f}", (xs[-1], ys[-1]), textcoords="offset points",
                          xytext=(0, 8 if name == high or apart else -16), ha="right", fontsize=9, color=TEXT_PRIMARY)
        axes.set_ylim(-0.05, 1.4)
        axes.set_yticks([0, 0.25, 0.5, 0.75, 1.0, 1.25])
        axes.set_title(game, fontsize=11, fontweight="bold", color=TEXT_PRIMARY, loc="left")
    grid[0].set_ylabel("progress of the best version so far", color=TEXT_SECONDARY)
    figure.legend(handles=[Line2D([], [], color=c, linewidth=2, label=t) for c, t in
                           ((ORANGE, "#23: no Fix F, 3 h 40 min per episode"), (BLUE, "#25: Fix F, 4 h per episode"))],
                  fontsize=9, frameon=False, loc="lower center", bbox_to_anchor=(0.5, -0.08), ncol=2)
    old._title(figure, "Against #23, only vc33 is clearly ahead",
               "Mean progress on seeds 1–5 of the best version after each round.", y=1.06)
    figure.tight_layout()
    return _save(figure, out, "vs_issue23.png")


def figure_lineage(game: str, data: dict[str, Any], out: str) -> str:
    rounds = data["games"][game]["rounds"]
    figure, axes = plt.subplots(figsize=(21, 5.2), facecolor=SURFACE)
    axes.set_axis_off()
    axes.plot([0, ROUNDS], [1, 1], color=GRID, linewidth=3, zorder=1)
    for r in rounds:
        x, style = r["round"], old.STYLE[r["decision"]]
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
            axes.text(x, y - 0.075, f"{r['progress']:.2f} · {r['summary']['clears']}/5", ha="center", va="center",
                      fontsize=8.5, color=TEXT_SECONDARY, zorder=4)
        else:
            axes.text(x, 0.25, "no new\nversion", ha="center", va="center", fontsize=8.5, color=TEXT_SECONDARY)
        if x:
            drops = sorted(r["dropped_by_check"].items(), key=lambda kv: -kv[1])
            lines = [f"{r['proposed']} proposed", f"{r['dropped']} dropped"]
            lines += [f"{c.replace('-name check', ' name')}: {n}" for c, n in drops[:4]]
            lines += [f"{k} dropped" for k in ("archive import", "compose") if r["by_type"]["dropped"].get(k)]
            lines += [f"{k} played" for k in _tags(r)]
            axes.text(x, -0.05, "\n".join(lines), ha="center", va="top", fontsize=8, color=TEXT_PRIMARY, linespacing=1.35)
    for y, text in ((1.0, "best\nversion"), (0.25, "rejected"), (-0.05, "edits")):
        axes.text(-0.55, y, text, ha="right", va="center" if y >= 0 else "top", fontsize=9, color=TEXT_SECONDARY)
    axes.legend(handles=[Line2D([], [], color=old.STYLE[d]["colour"], linewidth=2, label=old.STYLE[d]["label"])
                         for d in ("baseline", "accepted", "rejected")],
                fontsize=9, frameon=False, loc="upper right", bbox_to_anchor=(1.0, 1.13), ncol=3)
    axes.set_xlim(-1.2, ROUNDS + 0.6)
    axes.set_ylim(-0.75, 1.5)
    axes.set_title(f"{game}: which versions were kept, and what happened to the proposed edits\n(box: mean progress · "
                   "Level 1 clears on seeds 1–5; archive imports are listed below; there was no compose edit)", fontsize=12,
                   color=TEXT_PRIMARY, loc="left")
    return _save(figure, out, f"{game}_lineage.png")


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------


def _hm(seconds: float) -> str:
    return f"{int(seconds // 3600)} h {int(seconds % 3600 // 60):02d}"


def _kinds(kinds: dict[str, int]) -> str:
    return ", ".join(f"{k} {n}" for k, n in sorted(kinds.items(), key=lambda kv: (-kv[1], kv[0]))) or "—"


def _group(numbers: dict[str, Any]) -> str:
    if not numbers["episodes"]:
        return "0 episodes"
    text = f"{numbers['called_in']}/{numbers['episodes']}"
    return text + (f"; {numbers['calls_per_episode']:g}; {numbers['first_call_action_median']:g}" if numbers["called_in"] else "")


def f3_tables(game: str, f3: dict[str, Any]) -> list[str]:
    out = [f"### {game}, final parent {f3['parent']} ({f3['own']['episodes']} evolution episodes)", ""]
    for level, block in f3["own"]["levels"].items():
        a, b = level_split.GROUP_NAMES.get(block["split"], ("all episodes", ""))
        out += [f"Level {level}: reached by {block['reached']}, cleared by {block['cleared']}.", "",
                f"| skill | {a} | {b} | in the clearing cell |" if b else f"| skill | {a} |", "|---|---|---|---|" if b else "|---|---|"]
        for sid, row in sorted(block["skills"].items(), key=lambda kv: (-sum(g["calls"] for g in kv[1]["groups"]), kv[0])):
            cells = [_group(g) for g in row["groups"]]
            clearing = f"{row['called_in_clearing_cell']}/{row['clearing_cells']}" if "clearing_cells" in row else "—"
            out.append(f"| `{f3['ids'][sid]}` | " + (f"{cells[0]} | {cells[1] if len(cells) > 1 else '—'} | {clearing} |" if b else f"{cells[0]} |"))
        out.append("")
    tested = [r for r in f3["tests"]["rows"] if "p_called" in r]
    low = [r for r in tested if min(r["p_called"], r["p_rate"]) < 0.05]
    out += [f"All skills of the run: {len(tested)} skill-and-level pairs have both groups; p < 0.05 (not corrected) in {len(low)}"
            + (": " + "; ".join(f"`{r['skill']}` on Level {r['level']}, called in {_group(r['groups'][0])} against "
                                f"{_group(r['groups'][1])}, calls per 10 actions {r['per_10_actions'][0]:g} against "
                                f"{r['per_10_actions'][1]:g}, p = {r['p_called']:g} (called) and {r['p_rate']:g} (rate)" for r in low)
               if low else "") + ".", ""]
    return out


def markdown(data: dict[str, Any]) -> str:
    n, lst, ends = old._n, old._list, old._ends
    out = ["# Issue #25: tables", "", "Generated by `python -m analysis.issue25_report`. Progress = Level 1 score (0 to 1) + levels "
           "cleared after Level 1.", ""]
    for game in GAMES:
        g = data["games"][game]
        out += [f"## {game}", "", "### Per round (seeds 1–5)", "",
                "| round | version | progress | cost | gate score | decision | Level 1 clears (at move) | Level 2 clears | "
                "tokens per level cleared | tokens per episode | time-limit endings (at move) | skills | wall h |",
                "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in g["rounds"]:
            if not r["version"]:
                out.append(f"| {r['round']} | — | — | — | — | no new version | — | — | — | — | — | — | {r['wall_h']} |")
                continue
            s = r["summary"]
            out.append(f"| {r['round']} | {r['version']} | {r['progress']:.4f} | {r['cost']:.4f} | {r['gate']:.4f} | {r['decision']} | "
                       f"{s['clears']}/5{' (' + lst(s['clear_actions']) + ')' if s['clears'] else ''} | {s['level2_cleared']}/5 | "
                       f"{n(s['tokens_per_level'])} | {n(s['tokens_per_episode'])} | {len(r['time_limit_at'])}/5 ({lst(r['time_limit_at'])}) | "
                       f"{len(r['skills'])} | {r['wall_h']} |")
        out += ["", "### Edits per round", "",
                "| round | proposed | dropped | dropped by check | played | SKILL ARCHIVE / F3 sections (characters) | whole Meta input |",
                "|---|---|---|---|---|---|---|"]
        for r in g["rounds"][1:]:
            c = r["section_chars"]
            out.append(f"| {r['round']} | {_kinds(r['by_type']['proposed'])} | {_kinds(r['by_type']['dropped'])} | "
                       f"{_kinds(r['dropped_by_check'])} | {'; '.join(r['edits']) or '—'} | {n(c.get('skill_archive'))} / "
                       f"{n(c.get('level_split'))} | {n(r['meta_input_chars'])} |")
        out += ["", "### Per block of five rounds", "",
                "| rounds | best before → after | versions played | accepted | Level 1 / Level 2 clears | tokens per level cleared "
                "| player tokens | Meta LLM tokens | edits proposed | dropped (by check) | wall h |", "|---|---|---|---|---|---|---|---|---|---|---|"]
        for name, b in g["blocks"].items():
            out.append(f"| {name} | {b['best_before'][0]} ({b['best_before'][1]:.2f}) → {b['best_after'][0]} ({b['best_after'][1]:.2f}) | "
                       f"{b['played']} | {b['accepted']} | {b['level1_clears']} / {b['level2_clears']} of {b['episodes']} | "
                       f"{n(b['tokens_per_level'])} | {n(b['tokens'])} | {n(b['meta_tokens'])} | {b['proposed']} | {b['dropped']} "
                       f"({_kinds(b['dropped_by_check'])}) | {b['wall_h']} |")
        t = g["total"]
        out += ["", f"All {t['n']} evolution episodes: Level 1 cleared {t['clears']}, Level 2 cleared {t['level2_cleared']}. Ended by: "
                f"{ends(t['ends'])}. {n(t['player_tokens'])} player tokens, {n(t['meta_tokens'])} Meta LLM tokens, {t['wall_h']} h of stages.", ""]
    out += ["## Final check (seeds 6–10), with #23's", "",
            "#23's episodes had 3 h 40 min, #25's 4 h.", "",
            "| game | run | version | progress (min–max) | Level 1 clears (at move) | Level 2 clears | tokens per level cleared | "
            "tokens per episode | ended by |", "|---|---|---|---|---|---|---|---|---|"]
    for game in GAMES:
        for run, version, item in final_groups(data["games"][game]):
            s = item["summary"]
            out.append(f"| {game} | {run} | {version} | {s['progress']:.4f} ({s['min']:.2f}–{s['max']:.2f}) | {s['clears']}/5"
                       f"{' (' + lst(s['clear_actions']) + ')' if s['clears'] else ''} | {s['level2_cleared']}/5 | "
                       f"{n(s['tokens_per_level'])} | {n(s['tokens_per_episode'])} | {ends(s['ends'])} |")
    out += ["", "## #23 and #25, all episodes up to rounds 5, 10 and 15 (seeds 1–5)", "",
            "| game | up to round | run | best version | highest level reached | levels cleared per episode | Level 1 / Level 2 clears | "
            "tokens per level cleared | rounds with no new version | edits dropped |", "|---|---|---|---|---|---|---|---|---|---|"]
    for game in GAMES:
        for r, pair in data["games"][game]["vs23"].items():
            for run, x in pair.items():
                out.append(f"| {game} | {r} | {run} | {x['best'][0]} ({x['best'][1]:.2f}) | {x['highest_level']} | {x['levels_per_episode']:.2f} | "
                           f"{x['level1_clears']} / {x['level2_clears']} of {x['episodes']} | {n(x['tokens_per_level'])} | {x['no_child']} | "
                           f"{x['dropped']}/{x['proposed']} ({x['dropped'] / max(1, x['proposed']):.0%}) |")
    out += ["", "## Edits by type, all rounds", "",
            "Proposed counts include the rule-based edits (promotions and deletes) and both attempts of a round.", "",
            "| game | proposed | dropped | in a played version | by the Meta LLM | dropped by check |", "|---|---|---|---|---|---|"]
    for game in GAMES:
        g = data["games"][game]
        out.append(f"| {game} | {_kinds(g['edits_by_type']['proposed'])} | {_kinds(g['edits_by_type']['dropped'])} | "
                   f"{_kinds(g['edits_by_type']['passed'])} | {_kinds(g['meta_by_kind'])} | {_kinds(g['dropped_by_check'])} |")
    out += ["", "## Which skill calls which", "", "| game | final parent | skills | calls between them | other versions with a skill "
            "that calls a skill |", "|---|---|---|---|---|"]
    for game in GAMES:
        g = data["games"][game]
        p = g["parent"]
        inside = [f"`{a}` → `{b}`" for a, called in p["calls"].items() for b in called]
        others = [f"{r['version']}: " + ", ".join(f"`{a}` → {', '.join(f'`{b}`' for b in c)}" for a, c in r["skill_calls_skill"].items())
                  for r in g["rounds"] if r["skill_calls_skill"] and r["version"] != p["version"]]
        out.append(f"| {game} | {p['version']} | {', '.join(f'`{s}`' for s in p['calls'])} | {', '.join(inside) or 'none'} | "
                   f"{'; '.join(others) or 'none'} |")
    out += ["", "## F3 for the final parents: skills in cleared vs failed levels", "",
            "Cells: episodes that called it / that had it; calls per episode; median action of the first call. Every evolution "
            "episode that had the skill with the same code, from any version.", ""]
    for game in GAMES:
        out += f3_tables(game, data["games"][game]["f3"])
    out += ["## Every episode that cleared a level", "",
            "Time: the episode's own clock at the clear. #23's episodes stopped at 3 h 40.", "",
            "| game | played in | version | seed | Level 1 at move (time) | Level 2 at move (time) | tokens to Level 1 | moves in all |",
            "|---|---|---|---|---|---|---|---|"]
    for c in data["clears"]:
        cells = [f"{c['steps'][k]} ({_hm(c['seconds'][k])})" if k in c["steps"] else "—" for k in ("1", "2")]
        out.append(f"| {c['game']} | {c['where']} | {c['version']} | {c['seed']} | {cells[0]} | {cells[1]} | {n(c['tokens'])} | {c['actions']} |")
    return "\n".join(out) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", default="runs")
    parser.add_argument("--out", default=os.path.join("results", "issue25"))
    args = parser.parse_args()
    old.END["budget_actions"] = "400 moves"
    data = build(args.runs)
    figures = os.path.join(args.out, "figures")
    os.makedirs(figures, exist_ok=True)
    with open(os.path.join(args.out, "report.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=1, ensure_ascii=False)
        handle.write("\n")
    with open(os.path.join(args.out, "tables.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(markdown(data))
    for path in [figure_progress(data, figures), figure_levels(data, figures), figure_final(data, figures),
                 figure_vs23(data, figures), *(figure_lineage(game, data, figures) for game in GAMES)]:
        print("wrote", path)
    print("wrote", os.path.join(args.out, "report.json"), "and tables.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
