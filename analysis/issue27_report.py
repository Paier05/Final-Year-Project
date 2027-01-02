"""Issue #27, final report: figures and tables from the three 5-round runs with
Fix G (ls20, ft09, vc33; 400 actions, 4 h per episode), the final check on
seeds 6-10, and earlier episodes of the same start versions. No model, no play.

    python -m analysis.issue27_report [--runs runs] [--out results/issue27]

Writes report.json, tables.md and figures/ under --out. Run it from the repo
root. It reads
- runs/<game>-v11 and runs/final_check_v11     this issue;
- runs/ls20-v8, runs/ls20-v10 and their final checks   ls20's v0 in #23, #25;
- runs/vc33-v10 and its final check            vc33's v5 in #25 (v0 here);
- runs/control_v8/ft09                         ft09's #18 v8 in #23's control;
- runs/control_v11/vc33                        the follow-up: vc33's v0 with G2 off.

What an episode row and a clear mean is #23's code (analysis/issue23_report.py).
"Same version" means the same harness files: compared by hash for ls20 and
vc33 (`same_files`); ft09's start has #18's v8 with the all-levels task
sentence, as the issue asks.
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import math
import os
import re
import statistics as st
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D

from analysis import issue23_report as old
from analysis.evolution import _save
from analysis.figures import SURFACE, TEXT_PRIMARY, TEXT_SECONDARY, _style
from evolve.action_loop import load_frames

GAMES, ROUNDS = old.GAMES, 5
BLUE, ORANGE = old.BLUE, old.ORANGE
EARLIER, NOW = "#a3a19b", TEXT_PRIMARY  # the switch figure's left half: not the colours of its right half
# ls20, Level 1: the switch's cell, the pattern it changes, and the lives.
SWITCH, PATTERN = (slice(30, 35), slice(19, 24)), (slice(55, 61), slice(3, 9))
GOAL_WORDS = re.compile(r"goal|target|exit|collect", re.I)
# (issue, folder of round 0's or the final check's episodes) of ls20's v0
LS20_V0 = (("#23", "ls20-v8"), ("#23", "final_check_v8/ls20"), ("#25", "ls20-v10"), ("#25", "final_check_v10/ls20"))


def fisher(a: int, n: int, b: int, m: int) -> float:
    """One-sided: a of n or fewer, when b of m is the other group."""
    k = a + b
    return sum(math.comb(n, i) * math.comb(m, k - i) for i in range(0, a + 1) if k - i <= m) / math.comb(n + m, k)


def same_files(one: str, two: str) -> bool:
    def digest(folder: str) -> str:
        h = hashlib.sha1()
        for root, _dirs, names in sorted(os.walk(folder)):
            for name in sorted(names):
                if name != "manifest.json":
                    with open(os.path.join(root, name), "rb") as handle:
                        h.update(name.encode() + handle.read().replace(b"\r\n", b"\n"))
        return h.hexdigest()
    return digest(one) == digest(two)


def ls20_episode(path: str) -> dict[str, Any]:
    """Touches of the switch on Level 1, and what the KEY CHANGES block listed."""
    frames = load_frames(path.replace("trajectories", "frames").replace(".jsonl", ".npz"))
    out: dict[str, Any] = {"path": path.replace("\\", "/"), "touches": [], "cleared": False, "actions": 0, "listed": 0,
                           "pattern": 0, "only_lives": 0, "lines_only_lives": 0, "goal_lines": 0}
    for turn in old._lines(path):
        if turn.get("type") != "tool_call":
            continue
        for a in turn.get("actions") or []:
            out["actions"] += 1
            out["cleared"] = out["cleared"] or bool(a.get("levels_completed"))
            if out["cleared"] or not a["action"].startswith("ACTION") or a.get("auto_reset") or a.get("frame_after") is None:
                continue
            f, g = np.asarray(frames[a["frame_before"]]), np.asarray(frames[a["frame_after"]])
            if f.shape == g.shape and (f[PATTERN] != g[PATTERN]).any() and (f[SWITCH] != g[SWITCH]).any():
                out["touches"].append(a["action_index"])
        regions = (turn.get("key_changes") or {}).get("regions") or []
        if regions:
            out["listed"] += 1
            out["pattern"] += any(r[0] >= 55 and r[2] <= 60 and r[3] <= 8 for r in regions)
            if all(r[0] >= 60 and r[1] >= 50 for r in regions):
                out["only_lives"] += 1
                line = re.search(r"KEY CHANGES:.*", str(turn.get("reply") or ""))
                out["lines_only_lives"] += bool(line)
                out["goal_lines"] += bool(line and GOAL_WORDS.search(line.group(0)))
    return out


def _paths(folder: str, number: int) -> list[str]:
    return sorted(p for p in glob.glob(os.path.join(folder, "trajectories", f"round_{number}", "seed_*.jsonl")))


def _final(folder: str) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for path in sorted(glob.glob(os.path.join(folder, "reports", "round_*", "episodes.json"))):
        for e in old._json(path):
            out.setdefault(e["version"], []).append(e)
    return out


def level2_clear(path: str) -> dict[str, int] | None:
    """The turn and the move (of the episode) that cleared Level 2."""
    turns = moves = 0
    for record in old._lines(path):
        if record.get("type") != "tool_call":
            continue
        turns += 1
        for a in record.get("actions") or []:
            moves += 1
            if int(a.get("levels_completed") or 0) >= 2:
                return {"turn": turns, "move": moves}
    return None


def drops(root: str, number: int) -> list[dict[str, str]]:
    """Each Meta edit of a round and what became of it."""
    folder = os.path.join(root, "reports", f"round_{number}")
    data = old._json(next(p for p in (os.path.join(folder, n) for n in ("validation.json", "attempts.json")) if os.path.exists(p)))
    out = []
    for i, attempt in enumerate(data["attempts"] if isinstance(data, dict) else data, 1):
        for kind in ("passed", "dropped"):
            out += [{"round": number, "attempt": i, "what": x["what"], "fate": "passed" if kind == "passed" else x.get("stage") or "?"}
                    for x in attempt[kind] if x.get("source") == "meta"]
    return out


def build(runs: str) -> dict[str, Any]:
    raw = {g: old._json(os.path.join(runs, f"{g}-v11", "archive.json")) for g in GAMES}
    final = {g: _final(os.path.join(runs, "final_check_v11", g)) for g in GAMES}
    for g in GAMES:
        if max(r["round"] for r in raw[g]["rounds"]) != ROUNDS or any(len(e) != 5 for e in final[g].values()) or len(final[g]) != 2:
            raise SystemExit(f"{g}: the run or the final check is not finished or not fetched")
    vc25 = next(v for v in old._json(os.path.join(runs, "vc33-v10", "archive.json"))["versions"] if v["version"] == "v5")
    vc25_all = vc25["episodes"] + _final(os.path.join(runs, "final_check_v10", "vc33"))["v5"]
    control = old._json(os.path.join(runs, "control_v8", "ft09", "reports", "round_0", "episodes.json"))
    g2_off = old._json(os.path.join(runs, "control_v11", "vc33", "reports", "round_0", "episodes.json"))
    if len(g2_off) != 10:
        raise SystemExit("the follow-up (runs/control_v11) is not finished or not fetched")
    everything = ([e for g in GAMES for v in raw[g]["versions"] for e in v["episodes"]]
                  + [e for g in GAMES for v in final[g].values() for e in v] + vc25_all + control + g2_off)
    ls20_jobs = {f"round {r['round']}": _paths(os.path.join(runs, "ls20-v11"), r["round"]) for r in raw["ls20"]["rounds"] if r.get("child")}
    versions = list(final["ls20"])  # the final check's rounds follow its labels: v0, then best@r5
    ls20_jobs |= {f"final check {v}": _paths(os.path.join(runs, "final_check_v11", "ls20"), i) for i, v in enumerate(versions)}
    before = {(issue, place): _paths(os.path.join(runs, *place.split("/")), 0) for issue, place in LS20_V0}
    with ProcessPoolExecutor(3) as pool:
        scans = {s["path"]: s for s in pool.map(old.scan, list(dict.fromkeys(old.local(e["trajectory"], runs) for e in everything)), chunksize=4)}
        touched = {s["path"]: s for s in pool.map(ls20_episode, [p for ps in [*ls20_jobs.values(), *before.values()] for p in ps], chunksize=2)}

    def rows(episodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return sorted((old.episode_row(e, scans[old.local(e["trajectory"], runs)]) | {"cost": (e["cost"] or {}).get("cost") if isinstance(e["cost"], dict) else e["cost"]}
                       for e in episodes), key=lambda r: r["seed"])

    out: dict[str, Any] = {"games": {}}
    for g in GAMES:
        by = {v["version"]: v for v in raw[g]["versions"]}
        rounds = []
        for r in raw[g]["rounds"]:
            v, m = by.get(r.get("child")), r.get("measures") or {}
            item = rows(v["episodes"]) if v else []
            rounds.append({"round": r["round"], "version": r.get("child"), "decision": r["decision"], "parent_after": r["parent_after"],
                           "parent_progress": by[r["parent_after"]]["score_mean"], "progress": v["score_mean"] if v else None,
                           "cost": v["cost_mean"] if v else None, "gate": v["gate_mean"] if v else None,
                           "reason": ((v or {}).get("gate") or {}).get("reason"), "episodes": item,
                           "summary": old.group(item) if item else None, "edits": m.get("edits") or {}, "fix_g": m.get("fix_g") or {},
                           "player_tokens": int(m.get("player_tokens") or 0), "meta_tokens": int(m.get("meta_tokens") or 0),
                           "version_fix_g": {k: x for k, x in (v or {}).get("fix_g", {}).items() if k != "key_changes"} if v else None,
                           "key_changes": {k: x for k, x in v["fix_g"]["key_changes"].items() if k != "by_seed"} if v else None,
                           "accepted_edits": [f"{x['what']} ({x['source']})" for x in (v or {}).get("edits_accepted") or []]})
        meta = [d for n in range(1, ROUNDS + 1) for d in drops(os.path.join(runs, f"{g}-v11"), n)]
        out["games"][g] = {"rounds": rounds, "best": raw[g]["snapshots"]["best@r5"]["version"], "meta": meta,
                           "final": {v: {"episodes": rows(e), "summary": old.group(rows(e))} for v, e in final[g].items()}}

    def touch_group(paths: list[str]) -> dict[str, Any]:
        items = [touched[p.replace("\\", "/")] for p in paths]
        first = [i["actions"] - i["touches"][0] for i in items if i["touches"]]
        return {"episodes": len(items), "touched": sum(bool(i["touches"]) for i in items), "touches": sum(len(i["touches"]) for i in items),
                "cleared": sum(i["cleared"] for i in items), "moves_after_first_touch": sorted(first),
                **{k: sum(i[k] for i in items) for k in ("listed", "pattern", "only_lives", "lines_only_lives", "goal_lines")}}

    ls20 = {k: touch_group(p) for k, p in ls20_jobs.items()}
    earlier = {i: touch_group([p for (issue, _), ps in before.items() if issue == i for p in ps]) for i in ("#23", "#25")}
    now = touch_group(ls20_jobs["round 0"] + ls20_jobs["final check v0"])
    both = (sum(e["touched"] for e in earlier.values()), sum(e["episodes"] for e in earlier.values()))
    fin = ls20["final check v0"]
    out["ls20_switch"] = {"here": ls20, "v0_before": earlier, "v0_now": now,
                          "p_touch_all": fisher(now["touched"], now["episodes"], *both),
                          "p_touch_final_check_only": fisher(fin["touched"], fin["episodes"], *both),
                          "same_files": all(same_files(os.path.join(runs, x, "harnesses", "v0"), os.path.join(runs, "ls20-v11", "harnesses", "v0"))
                                            for x in ("ls20-v8", "ls20-v10"))}

    def start(g: str) -> list[dict[str, Any]]:
        return out["games"][g]["rounds"][0]["episodes"] + out["games"][g]["final"]["v0"]["episodes"]

    def side(items: list[dict[str, Any]]) -> dict[str, Any]:
        level2 = [r["level2"] for r in items if r["level2"]]
        return {"episodes": len(items), "level1": sum(r["cleared"] for r in items), "level2": sum(r["levels_completed"] >= 2 for r in items),
                "level2_moves": sorted(int(x["actions"]) for x in level2), "level2_turns": sorted(int(x["turns"]) for x in level2)}

    a, b = side(start("vc33")), side(rows(vc25_all))
    out["same_version"] = {
        "vc33": {"now": a, "before": b, "where": "#25, v5 (seeds 1-5 and 6-10)", "p_level2": fisher(a["level2"], a["episodes"], b["level2"], b["episodes"]),
                 "same_files": same_files(os.path.join(runs, "vc33-v10", "harnesses", "v5"), os.path.join(runs, "vc33-v11", "harnesses", "v0"))},
        "ft09": {"now": side(start("ft09")), "before": side(rows(control)), "where": "#23's control of #18's v8 (seeds 6-10)"}}
    # The follow-up: the same vc33 files in #25, here with G2, and here without.
    v0_on = raw["vc33"]["versions"][0]["episodes"] + final["vc33"]["v0"]
    groups = {"#25, before G2 existed": vc25_all, "#27, G2 on": v0_on, "follow-up, G2 off": g2_off}
    follow: dict[str, Any] = {}
    for name, items in groups.items():
        clears = [c | {"seed": int(e["seed"])} for e in items if (c := level2_clear(old.local(e["trajectory"], runs)))]
        follow[name] = side(rows(items)) | {"turns": sorted(int(e["turns"]) for e in items), "clears": sorted(clears, key=lambda c: c["turn"])}
        if len(clears) != follow[name]["level2"]:
            raise SystemExit(f"{name}: {len(clears)} Level 2 clears in the trajectories, {follow[name]['level2']} in the records")
    x25, on, off = follow.values()
    every_on = [e for v in raw["vc33"]["versions"] for e in v["episodes"]] + [e for v in final["vc33"].values() for e in v]
    on_all = (sum(int(e["levels_completed"]) >= 2 for e in every_on), len(every_on))
    both_off = (x25["level2"] + off["level2"], x25["episodes"] + off["episodes"])
    out["follow_up"] = {
        "groups": follow, "p_planned": fisher(on["level2"], on["episodes"], off["level2"], off["episodes"]),
        "off_total": both_off, "p_with_25": fisher(on["level2"], on["episodes"], *both_off),
        "all_vc33_with_g2": on_all, "p_all_with_g2": fisher(*on_all, *both_off),
        "longest_g2_on": max(on["turns"]), "off_clears_by_then": sum(c["turn"] <= max(on["turns"]) for c in off["clears"]),
        "same_files": all(same_files("baselines/issue27_start_vc33", os.path.join(runs, *p)) for p in
                          (("vc33-v10", "harnesses", "v5"), ("vc33-v11", "harnesses", "v0")))}
    kids27 = [e for r in out["games"]["vc33"]["rounds"][1:] for e in r["episodes"]]
    later25 = [v for v in old._json(os.path.join(runs, "vc33-v10", "archive.json"))["versions"] if int(v["version"][1:]) > 5]
    kids25 = [e for v in later25 for e in v["episodes"]]
    x, y = sum(e["cleared"] for e in kids27), sum(bool(e["solved"]) for e in kids25)
    out["g1_level1_kept"] = {"here": [x, len(kids27)], "#25 after v5": [y, len(kids25)], "versions_25": [v["version"] for v in later25],
                             "p": fisher(y, len(kids25), x, len(kids27))}
    return out


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------


def figure_progress(data: dict[str, Any], out: str) -> str:
    figure, grid = plt.subplots(1, 3, figsize=(14, 4.6), facecolor=SURFACE, sharey=True)
    rng = np.random.default_rng(27)
    for axes, game in zip(grid, GAMES):
        _style(axes)
        rounds = data["games"][game]["rounds"]
        axes.step([r["round"] for r in rounds], [r["parent_progress"] for r in rounds], where="post", color=TEXT_PRIMARY, linewidth=1.6, zorder=2)
        for r in rounds:
            x, style = r["round"], old.STYLE[r["decision"]]
            if not r["version"]:
                axes.text(x, 1.04, "no new\nversion", ha="center", va="bottom", fontsize=8, color=TEXT_SECONDARY)
                continue
            axes.scatter(x + rng.uniform(-0.17, 0.17, 5), [e["progress"] for e in r["episodes"]], s=18, color=style["colour"],
                         alpha=0.45, zorder=3, linewidths=0)
            axes.scatter([x], [r["progress"]], s=85, marker=style["marker"], color=style["colour"], edgecolors=SURFACE, linewidths=1.5, zorder=4)
            axes.text(x, 1.04, f"{r['version']}\n{r['summary']['clears']}/5", ha="center", va="bottom", fontsize=9, color=TEXT_PRIMARY)
        axes.set_xticks(range(ROUNDS + 1))
        axes.set_xlim(-0.5, ROUNDS + 0.5)
        axes.set_ylim(0, 1.22)
        axes.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
        axes.set_xlabel("round", color=TEXT_SECONDARY)
        axes.set_title(game, fontsize=11, fontweight="bold", color=TEXT_PRIMARY, loc="left")
    grid[0].set_ylabel("progress (1 = Level 1 cleared)", color=TEXT_SECONDARY)
    handles = [Line2D([], [], color=old.STYLE[d]["colour"], marker=old.STYLE[d]["marker"], linestyle="", markersize=8, label=old.STYLE[d]["label"])
               for d in ("baseline", "accepted", "rejected")]
    handles += [Line2D([], [], color=TEXT_SECONDARY, marker="o", linestyle="", markersize=4, alpha=0.6, label="one episode"),
                Line2D([], [], color=TEXT_PRIMARY, linewidth=1.6, label="best version so far")]
    figure.legend(handles=handles, fontsize=9, frameon=False, loc="lower center", bbox_to_anchor=(0.5, -0.07), ncol=5)
    old._title(figure, "Five rounds: no game got past Level 1",
               "Each round's new version on seeds 1–5 (large mark = mean). n/5 = episodes that cleared Level 1. No episode cleared Level 2.", y=1.07)
    figure.tight_layout()
    return _save(figure, out, "progress_per_round.png")


def figure_final(data: dict[str, Any], out: str) -> str:
    figure, grid = plt.subplots(1, 3, figsize=(12, 4.3), facecolor=SURFACE, sharey=True)
    rng = np.random.default_rng(11)
    for axes, game in zip(grid, GAMES):
        _style(axes)
        g = data["games"][game]
        for x, v in enumerate(("v0", g["best"])):
            item, colour = g["final"][v], ORANGE if v == "v0" else BLUE
            axes.scatter(x + rng.uniform(-0.14, 0.14, 5), [e["progress"] for e in item["episodes"]], s=26, color=colour, alpha=0.5, linewidths=0, zorder=3)
            axes.plot([x - 0.25, x + 0.25], [item["summary"]["progress"]] * 2, color=colour, linewidth=3.2, zorder=4, solid_capstyle="round")
            axes.text(x, 1.06, f"{item['summary']['progress']:.2f}\nLevel 1: {item['summary']['clears']}/5", ha="center", va="bottom", fontsize=9, color=TEXT_PRIMARY)
        axes.set_xticks([0, 1], ["v0\nstart", f"{g['best']}\nbest after round 5"], fontsize=9, color=TEXT_PRIMARY)
        axes.set_xlim(-0.6, 1.6)
        axes.set_ylim(0, 1.27)
        axes.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
        axes.set_title(game, fontsize=11, fontweight="bold", color=TEXT_PRIMARY, loc="left")
    grid[0].set_ylabel("progress (1 = Level 1 cleared)", color=TEXT_SECONDARY)
    old._title(figure, "New seeds: the evolved versions are no better than their starts",
               "Final check, seeds 6–10. Dot = one episode, bar = mean. No episode cleared Level 2.", y=1.07)
    figure.tight_layout()
    return _save(figure, out, "final_check.png")


def figure_switch(data: dict[str, Any], out: str) -> str:
    s = data["ls20_switch"]
    figure, (left, right) = plt.subplots(1, 2, figsize=(13, 3.7), facecolor=SURFACE, gridspec_kw={"width_ratios": [1, 1.25]})
    _style(left, grid_axis="x")
    bars = [("#23, no block", s["v0_before"]["#23"], EARLIER), ("#25, no block", s["v0_before"]["#25"], EARLIER), ("#27, with the block", s["v0_now"], NOW)]
    for y, (name, item, colour) in enumerate(bars):
        left.barh(y, item["touched"], height=0.5, color=colour, zorder=3)
        left.text(item["touched"] + 0.15, y, f"{item['touched']} of {item['episodes']}", va="center", fontsize=10, color=TEXT_PRIMARY)
    left.set_yticks(range(3), [b[0] for b in bars], fontsize=9.5, color=TEXT_PRIMARY)
    left.set_xlim(0, 10.9)
    left.set_xticks(range(0, 11, 2))
    left.invert_yaxis()
    left.set_xlabel("episodes that touched the switch at least once", color=TEXT_SECONDARY)
    left.set_title("Same start version (v0), 10 episodes each", fontsize=10.5, color=TEXT_PRIMARY, loc="left")
    _style(right, grid_axis="x")
    names = list(s["here"])
    for y, name in enumerate(names):
        item = s["here"][name]
        lives, pattern = 100 * item["only_lives"] / item["listed"], 100 * item["pattern"] / item["listed"]
        right.barh(y, lives - 0.5, height=0.55, color=ORANGE, zorder=3)
        right.barh(y, pattern, left=100 - pattern, height=0.55, color=BLUE, zorder=3)
        for x, value in ((lives / 2, lives), (100 - pattern / 2, pattern)):
            if value >= 8:
                right.text(x, y, f"{value:.0f}%", ha="center", va="center", fontsize=8.5, color="white", fontweight="bold", zorder=4)
    labels = {r["round"]: r["version"] for r in data["games"]["ls20"]["rounds"]}
    right.set_yticks(range(len(names)), [f"{n} ({labels[int(n[6:])]})" if n.startswith("round") else n for n in names], fontsize=9, color=TEXT_PRIMARY)
    right.invert_yaxis()
    right.set_xlim(0, 100)
    right.set_xlabel("% of the turns in which the block listed something", color=TEXT_SECONDARY)
    right.set_title("What the block listed on ls20", fontsize=10.5, color=TEXT_PRIMARY, loc="left")
    figure.legend(handles=[Line2D([], [], color=c, linewidth=7, label=t) for c, t in ((ORANGE, "only the lives counter"), (BLUE, "the pattern the switch changes"))],
                  fontsize=9, frameon=False, loc="lower center", bbox_to_anchor=(0.78, -0.1), ncol=2)
    old._title(figure, "ls20: with KEY CHANGES on, the player reached the switch far less often",
               "The switch is the square that changes the pattern in the bottom-left corner; Level 1 cannot be cleared without it.", y=1.1)
    figure.tight_layout()
    return _save(figure, out, "ls20_switch.png")


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------


def _l(values: list[int]) -> str:
    return ", ".join(str(v) for v in values) or "—"


def markdown(data: dict[str, Any]) -> str:
    out = ["# Issue #27: tables", "", "Made by `python -m analysis.issue27_report`. Seeds 1–5 in the rounds, 6–10 in the final check.", ""]
    out += ["## Rounds", "", "| game | round | version | decision | progress | cost | Level 1 | cleared at move | reached Level 2: moves there | turns there | edits proposed / dropped |",
            "|---|---|---|---|---|---|---|---|---|---|---|"]
    for g in GAMES:
        for r in data["games"][g]["rounds"]:
            e = f"{r['edits'].get('proposed', 0)} / {r['edits'].get('dropped', 0)}"
            if not r["version"]:
                out.append(f"| {g} | {r['round']} | — | {r['decision']} | | | | | | | {e} |")
                continue
            s = r["summary"]
            out.append(f"| {g} | {r['round']} | {r['version']} | {r['decision']} | {r['progress']:.2f} | {r['cost']:.3f} | {s['clears']}/5 | {_l(s['clear_actions'])} | "
                       f"{_l(sorted(s['level2_actions']))} | {_l(sorted(s['level2_turns']))} | {e} |")
    out += ["", "## Final check", "", "| game | version | progress | cost | Level 1 | cleared at move | moves on Level 2 | turns on Level 2 |", "|---|---|---|---|---|---|---|---|"]
    for g in GAMES:
        for v, item in data["games"][g]["final"].items():
            s = item["summary"]
            out.append(f"| {g} | {v} | {s['progress']:.2f} | {st.fmean([e['cost'] for e in item['episodes']]):.3f} | {s['clears']}/5 | {_l(s['clear_actions'])} | "
                       f"{_l(sorted(s['level2_actions']))} | {_l(sorted(s['level2_turns']))} |")
    out += ["", "## G1: protected text", "", "| game | round | protected lines | appends proposed / passed | dropped as `protected_text` |", "|---|---|---|---|---|"]
    for g in GAMES:
        for r in data["games"][g]["rounds"][1:]:
            f = r["fix_g"]
            out.append(f"| {g} | {r['round']} | {f['protected_lines']} | {f['append_proposed']} / {f['append_passed']} | {f['dropped_protected_text']} |")
    k = data["g1_level1_kept"]
    out += ["", f"vc33, Level 1 clears of the versions after the best one: {k['here'][0]} of {k['here'][1]} here, {k['#25 after v5'][0]} of {k['#25 after v5'][1]} in #25 "
            f"({', '.join(k['versions_25'])}); one-sided Fisher p = {k['p']:.2g}.", ""]
    out += ["## G2: the KEY CHANGES block", "", "| game | version | turns | block listed something | player answered | notes mention it |", "|---|---|---|---|---|---|"]
    for g in GAMES:
        for r in data["games"][g]["rounds"]:
            if r["version"]:
                c = r["key_changes"]
                out.append(f"| {g} | {r['version']} | {c['turns']} | {c['turns_listed']} | {c['turns_answered']} | {c['turns_notes_use']} |")
    s = data["ls20_switch"]
    out += ["", "### ls20: the switch", "", "| episodes | touched it | touches | Level 1 cleared | moves from first touch to the end | turns listing: any / the switch's pattern / only the lives counter | "
            "lines on the lives counter that name a goal, target, exit or something to collect |", "|---|---|---|---|---|---|---|"]
    for name, item in [(f"v0 in {i}", x) for i, x in s["v0_before"].items()] + [("v0 here (round 0 + final check)", s["v0_now"])] + list(s["here"].items()):
        out.append(f"| {name} | {item['touched']} of {item['episodes']} | {item['touches']} | {item['cleared']} | {_l(item['moves_after_first_touch'])} | "
                   f"{item['listed']} / {item['pattern']} / {item['only_lives']} | {item['goal_lines']} of {item['lines_only_lives']} |")
    out += ["", f"v0 here against #23 and #25 together: one-sided Fisher p = {s['p_touch_all']:.2g}; the final check alone: p = {s['p_touch_final_check_only']:.2g}. "
            f"Same harness files: {s['same_files']}.", "", "### The same start versions before", "",
            "| game | where | Level 1 | Level 2 | moves on Level 2 | turns on Level 2 |", "|---|---|---|---|---|---|"]
    for g, item in data["same_version"].items():
        for where, x in ((item["where"], item["before"]), ("here, v0 (round 0 + final check)", item["now"])):
            out.append(f"| {g} | {where} | {x['level1']} of {x['episodes']} | {x['level2']} of {x['episodes']} | {_l(x['level2_moves'])} | {_l(x['level2_turns'])} |")
    out += ["", f"vc33, Level 2: one-sided Fisher p = {data['same_version']['vc33']['p_level2']:.2g}. Same harness files: {data['same_version']['vc33']['same_files']}.", ""]
    f = data["follow_up"]
    out += ["## Follow-up: vc33's start version with G2 off", "", "| episodes | Level 1 | Level 2 | Level 2 cleared in turn (move) | turns per episode | moves on Level 2 |", "|---|---|---|---|---|---|"]
    for name, x in f["groups"].items():
        when = ", ".join("{turn} ({move})".format(**c) for c in x["clears"]) or "—"
        out.append(f"| {name} | {x['level1']} of {x['episodes']} | {x['level2']} of {x['episodes']} | {when} | "
                   f"{_l(x['turns'])} | {_l(x['level2_moves'])} |")
    out += ["", f"One-sided Fisher, planned test (G2 on against the follow-up): p = {f['p_planned']:.2g}. Not planned: with #25's episodes added "
            f"({f['off_total'][0]} of {f['off_total'][1]}) p = {f['p_with_25']:.2g}; all vc33 episodes with G2, any version ({f['all_vc33_with_g2'][0]} of {f['all_vc33_with_g2'][1]}), p = {f['p_all_with_g2']:.2g}. "
            f"The longest G2 episode had {f['longest_g2_on']} turns; {f['off_clears_by_then']} of the follow-up's clears came by then. Same harness files: {f['same_files']}.", ""]
    out += ["## G3: general skills (ft09)", "", "| round.attempt | edit | what happened |", "|---|---|---|"]
    out += [f"| {d['round']}.{d['attempt']} | {d['what']} | {d['fate']} |" for d in data["games"]["ft09"]["meta"]]
    return "\n".join(out) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", default="runs")
    parser.add_argument("--out", default=os.path.join("results", "issue27"))
    args = parser.parse_args()
    data = build(args.runs)
    figures = os.path.join(args.out, "figures")
    for name, text in (("report.json", json.dumps(data, indent=1, ensure_ascii=False) + "\n"), ("tables.md", markdown(data))):
        with open(os.path.join(args.out, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    for path in (figure_progress(data, figures), figure_final(data, figures), figure_switch(data, figures)):
        print("wrote", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
