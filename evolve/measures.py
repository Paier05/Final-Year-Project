"""Per-round and per-run measures of an evolve run (issue #18).

Written into archive.json after every gate (when the config has `measures:
true`), and rebuilt the same way from a copied-back run by the report
scripts: everything here reads the run's own files (archive.json,
reports/round_N/, harnesses/, run_state.json). Deterministic, no model.

Tokens are counted from the model's responses, never from time: player tokens
are each episode's tokens_in + tokens_out (the endpoint's `usage`, summed by
harness/model.py); Meta LLM tokens are the round's Propose calls plus the
fact-check's claim extraction (the only calls the Meta model makes).

Per version (`efficiency`, `harness_size`), on its 5 episodes:
    tokens per clear            all player tokens of the episodes / clears
                                (None = "no clear"); failed episodes count
    tokens per cleared episode  median player tokens of the cleared episodes
    actions per cleared episode median actions to the clear
    cheapest clear              the cleared episode with the fewest player
                                tokens: tokens, actions, seed
    tokens per episode          median player tokens over all episodes
    score per 1M tokens         sum of goal-progress scores / player tokens,
                                x 1e6: an efficiency number with no clear

Per round (`measures` on archive["rounds"][i]): the candidate's efficiency,
the best-so-far (the parent after the gate), Meta tokens, edits proposed and
dropped by each Validate check, the Meta input size, harness size, the last
accepted round, cumulative run tokens, wall time.

Per run (archive["summary"]): rounds 1..S vs S+1..N (S = the snapshot round,
5): gain in best-so-far score, change in the best version's tokens per clear,
player + Meta tokens, wall time, gain per 1M tokens, accepted versions, edits
and drops; the plateau start; archive["snapshots"]["best@rS"] = the parent
after round S's gate.

Wall time of a round = the sum of its stages' durations in run_state.json
(evaluate = the parallel batch). Time spent on episodes cut by the end of a
job and replayed in the next is not in it; the run's total (time_used_s) is.

Issue #23 (episodes played past Level 1), added to a version's efficiency as
`levels` (`level_measures`):
    levels completed per episode, highest level reached
    per level: episodes that reached it, clears, actions, tokens, game overs
    tokens per level cleared   all player tokens / all levels cleared
    Level 1 only (comparable with #18): clear rate, tokens per clear, the
                               action of each clear, clears after action 200
                               (#18's budget would have missed them)
    per-level efficiency       min(1, human actions / agent actions)^2 per
                               level reached (0 if not cleared), the agent's
                               actions = from the level's first action to its
                               first clear; human baselines from the SDK
    end reasons                how each episode ended
"tokens_per_clear" etc. above stay about Level 1 (`solved` = Level 1 cleared;
#18's episodes ended there, so its "per clear" numbers compare with these).
Issue #25 (config `fix_f`): per round, `fix_f` (evolve/fix_f.py): edits by
type, archive imports and compose edits included, and the size of the two new
sections of the Meta input; per version with a composed skill in its harness,
`composed`: the player's own calls to it and to its parts, per level.
The run summary's blocks follow the snapshots (#23: 1-5, 6-10, 11-15,
16-20; #18: 1-5, 6-10).
"""

from __future__ import annotations

import datetime as dt
import os
import statistics
from collections import Counter
from typing import Any

from evolve import fix_f, fix_g
from evolve.checkpoint import read_json
from evolve.harness import CORE_PROMPTS, Harness, load_harness

# Validate's drop stages (evolve/validate.py), in check order. A merge that
# fails its replay is "merge-eq"; "propose" = over the per-round edit cap.
DROP_CHECKS = ("repeat", "applies", "static tests", "skill-name check", "load test", "replay", "merge-eq",
               "skill test", "fact-check", "state-change", "compose_weaker", "propose")
PLATEAU_WINDOW = 3


def _median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def player_tokens(episode: dict[str, Any]) -> int:
    return int(episode.get("tokens_in") or 0) + int(episode.get("tokens_out") or 0)


def clear_actions(episode: dict[str, Any]) -> int:
    """Actions to the Level-1 clear (#18: the episode ended there)."""
    steps = episode.get("steps_to_clear")
    return int(steps if steps is not None else episode.get("actions_used") or 0)


def efficiency(episodes: list[dict[str, Any]]) -> dict[str, Any]:
    clears = [e for e in episodes if e.get("solved")]
    tokens = [player_tokens(e) for e in episodes]
    total = sum(tokens)
    scores = [float(e.get("score") or 0.0) for e in episodes]
    cheapest = min(clears, key=lambda e: (player_tokens(e), e.get("seed") or 0)) if clears else None
    return {
        "n_episodes": len(episodes),
        "n_clears": len(clears),
        "clear_rate": round(len(clears) / len(episodes), 4) if episodes else None,
        "player_tokens": total,
        "player_tokens_in": sum(int(e.get("tokens_in") or 0) for e in episodes),
        "player_tokens_out": sum(int(e.get("tokens_out") or 0) for e in episodes),
        "tokens_per_clear": round(total / len(clears)) if clears else None,
        "tokens_per_cleared_episode": _median([player_tokens(e) for e in clears]),
        "actions_per_cleared_episode": _median([clear_actions(e) for e in clears]),
        "cheapest_clear": ({"tokens": player_tokens(cheapest), "actions": clear_actions(cheapest),
                            "seed": cheapest.get("seed")} if cheapest else None),
        "tokens_per_episode": _median(tokens),
        "actions_per_episode": _median([int(e.get("actions_used") or 0) for e in episodes]),
        "score_mean": round(statistics.fmean(scores), 4) if scores else None,
        "score_per_1m_tokens": round(sum(scores) / total * 1e6, 4) if total else None,
        **({"levels": level_measures(episodes)} if episodes and "level1_score" in episodes[0] else {}),
    }


# #18's action budget: a Level-1 clear after this action would have been missed.
BUDGET_18 = 200


def level_efficiency(episode: dict[str, Any], level: int) -> float | None:
    """min(1, human / agent)^2 for one level the episode reached; 0 if it did
    not clear it; None without a human baseline. The agent's actions run from
    the level's first action to its first clear."""
    stats = (episode.get("per_level") or {}).get(str(level))
    baselines = episode.get("human_baselines") or []
    if stats is None or level > len(baselines):
        return None
    if stats.get("cleared_at") is None:
        return 0.0
    agent = int(stats["cleared_at"]) - int(stats["first_action"]) + 1
    return round(min(1.0, baselines[level - 1] / max(1, agent)) ** 2, 4)


def level_measures(episodes: list[dict[str, Any]]) -> dict[str, Any]:
    """#23: what an episode did on each level (see the module docstring)."""
    total = sum(player_tokens(e) for e in episodes)
    cleared = sum(int(e.get("levels_completed") or 0) for e in episodes)
    numbers = sorted({int(k) for e in episodes for k in (e.get("per_level") or {})})
    per_level = {}
    for level in numbers:
        mine = [e for e in episodes if str(level) in (e.get("per_level") or {})]
        stats = [e["per_level"][str(level)] for e in mine]
        eff = [x for x in (level_efficiency(e, level) for e in mine) if x is not None]
        per_level[str(level)] = {
            "episodes_reached": len(mine),
            "clears": sum(1 for x in stats if x.get("cleared_at") is not None),
            "actions": sum(int(x.get("actions") or 0) for x in stats),
            "tokens": sum(int(x.get("tokens") or 0) for x in stats),
            "turns": sum(int(x.get("turns") or 0) for x in stats),
            "game_overs": sum(int(x.get("game_overs") or 0) for x in stats),
            "resets": sum(int(x.get("resets") or 0) for x in stats),
            "actions_to_clear": [int(x["cleared_at"]) - int(x["first_action"]) + 1 for x in stats
                                 if x.get("cleared_at") is not None],
            "efficiency": eff,
            "efficiency_mean": round(statistics.fmean(eff), 4) if eff else None,
            "human_baseline": next((e["human_baselines"][level - 1] for e in mine
                                    if len(e.get("human_baselines") or []) >= level), None),
        }
    l1 = [e for e in episodes if e.get("solved")]
    l1_steps = [int(e["steps_to_clear"]) for e in l1 if e.get("steps_to_clear") is not None]
    return {
        "levels_completed": [int(e.get("levels_completed") or 0) for e in episodes],
        "highest_level": [int(e.get("highest_level") or 1) for e in episodes],
        "levels_cleared": cleared,
        "tokens_per_level_cleared": round(total / cleared) if cleared else None,
        "per_level": per_level,
        "level1": {
            "clears": len(l1),
            "clear_rate": round(len(l1) / len(episodes), 4) if episodes else None,
            "tokens_per_clear": round(total / len(l1)) if l1 else None,
            "clear_actions": sorted(l1_steps),
            "clears_after_action_200": sum(1 for n in l1_steps if n > BUDGET_18),
        },
        "end_reasons": dict(Counter(str(e.get("end_reason")) for e in episodes)),
        "game_overs": sum(int(e.get("game_overs") or 0) for e in episodes),
        "game_restarts": sum(int(e.get("game_restarts") or 0) for e in episodes),
        "wall_time_s": [float(e.get("wall_time_s") or 0.0) for e in episodes],
    }


def harness_size(harness: Harness, cfg: dict[str, Any]) -> dict[str, Any]:
    """Skills, steps and prompts; `notes_chars` = the prompts other than the
    fixed system and format ones (a strategy or knowledge prompt the loop
    added); `system_prompt_chars` = what the player reads every turn."""
    action_log = bool((cfg.get("action_record") or {}).get("enabled"))
    return {
        "skills": len(harness.skills),
        "skill_names": sorted(harness.skills),
        "skill_chars": sum(len(s) for s in harness.skills.values()),
        "skill_lines": sum(len(s.splitlines()) for s in harness.skills.values()),
        "steps": len(harness.steps),
        "step_chars": sum(len(s) for s in harness.steps),
        "prompt_chars": {k: len(v) for k, v in harness.prompts.items()},
        "notes_chars": sum(len(v) for k, v in harness.prompts.items() if k not in CORE_PROMPTS),
        "system_prompt_chars": len(harness.render_system(int(cfg["budget"]["actions_per_turn"]), action_log,
                                                         fix_g.step_line(cfg))),
    }


def drop_check(item: dict[str, Any]) -> str:
    stage = str(item.get("stage") or "")
    edit = item.get("edit") if isinstance(item.get("edit"), dict) else {}
    op = item.get("op") or edit.get("op")
    return "merge-eq" if stage == "replay" and op == "merge" else stage


def meta_round(attempts: list[dict[str, Any]]) -> dict[str, Any]:
    """The Meta model's calls in one round: Propose (one per attempt) and the
    fact-check's claim extraction."""
    calls = [a["meta"] for a in attempts if a.get("meta")]
    extraction = [(a.get("info") or {}).get("factcheck_extraction") or {} for a in attempts]
    propose_in = sum(int(m.get("tokens_in") or 0) for m in calls)
    propose_out = sum(int(m.get("tokens_out") or 0) for m in calls)
    fact = sum(int(x.get("tokens_in") or 0) + int(x.get("tokens_out") or 0) for x in extraction)
    chars = [int(m.get("prompt_chars") or 0) for m in calls]
    return {
        "propose_calls": len(calls),
        "propose_tokens_in": propose_in,
        "propose_tokens_out": propose_out,
        "factcheck_calls": sum(int(x.get("calls") or 0) for x in extraction),
        "factcheck_tokens": fact,
        "tokens": propose_in + propose_out + fact,
        "input_chars": chars,
        "input_chars_max": max(chars) if chars else None,
        "parse_errors": sum(1 for m in calls if m.get("parse_error")),
    }


def edits_round(attempts: list[dict[str, Any]]) -> dict[str, Any]:
    """Edits proposed over the round's attempts and where each was dropped."""
    rules = sum(len(a.get("rules") or []) for a in attempts)
    meta = sum(len((a.get("meta") or {}).get("edits") or []) + len((a.get("meta") or {}).get("over_cap") or [])
               for a in attempts)
    dropped = [d for a in attempts for d in a.get("dropped") or []]
    counts = Counter(drop_check(d) for d in dropped)
    final = attempts[-1] if attempts else {}
    return {
        "proposed": rules + meta,
        "proposed_rule": rules,
        "proposed_meta": meta,
        "attempts": len(attempts),
        "passed": len(final.get("passed") or []),
        "dropped": len(dropped),
        "dropped_by_check": {k: counts[k] for k in DROP_CHECKS if counts.get(k)}
        | {k: v for k, v in counts.items() if k not in DROP_CHECKS},
        "repeat_drops": counts.get("repeat", 0),
    }


def round_wall_s(completed: list[dict[str, Any]], round_index: int) -> float:
    return round(sum(float(c.get("seconds") or 0.0) for c in completed
                     if c.get("round") == round_index and c.get("unit") == "stage"), 1)


def plateau_start(rounds: list[dict[str, Any]], window: int = PLATEAU_WINDOW) -> int | None:
    """The first round r after which no version was accepted for `window`
    rounds in a row (r+1 .. r+window all played, none accepted); None when no
    such run of rounds exists (yet)."""
    decided = {r["round"]: r.get("decision") == "accepted" for r in rounds}
    for start in sorted(decided):
        later = [start + k for k in range(1, window + 1)]
        if all(k in decided for k in later) and not any(decided[k] for k in later):
            return start
    return None


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def record_snapshots(archive: dict[str, Any], snapshot_rounds: list[int]) -> list[str]:
    """`best@rS` = the parent after round S's gate, once that round is in the
    archive. Written once; returns the labels added."""
    snaps = archive.setdefault("snapshots", {})
    versions = {v["version"]: v for v in archive["versions"]}
    added = []
    for s in snapshot_rounds:
        label = f"best@r{int(s)}"
        row = next((r for r in archive["rounds"] if r["round"] == int(s)), None)
        if row is None or label in snaps:
            continue
        entry = versions[row["parent_after"]]
        snaps[label] = {"version": entry["version"], "round": int(s), "version_round": entry["round"],
                        "score_mean": entry["score_mean"], "clear_rate": entry.get("clear_rate"),
                        "recorded_at": _now()}
        added.append(label)
    return added


def refresh(archive: dict[str, Any], root: str, cfg: dict[str, Any],
            state: dict[str, Any] | None = None) -> dict[str, Any]:
    """Recompute every version's efficiency and size, every round's measures
    and the run summary, in place, from the files under `root`."""
    versions = {v["version"]: v for v in archive["versions"]}
    harness_root = os.path.join(root, "harnesses")
    for entry in archive["versions"]:
        entry["efficiency"] = efficiency(entry["episodes"])
        if os.path.exists(os.path.join(harness_root, entry["version"], "manifest.json")):
            entry["harness_size"] = harness_size(load_harness(entry["version"], harness_root), cfg)
    if any(fix_f.flags(cfg).values()):  # #25
        fix_f.record_measures(archive, root)
    if any(fix_g.flags(cfg).values()):  # #27
        fix_g.record_measures(archive, lambda name: load_harness(name, harness_root), cfg)
    completed = (state or {}).get("completed") or []
    last_accepted = last_improved = None
    previous_best = None
    cumulative = 0
    for row in sorted(archive["rounds"], key=lambda r: r["round"]):
        index = row["round"]
        rdir = os.path.join(root, "reports", f"round_{index}")
        attempts = (read_json(os.path.join(rdir, "validation.json")) or {}).get("attempts") or []
        analysis = read_json(os.path.join(rdir, "analysis.json")) or {}
        child = versions.get(row["child"]) if row.get("child") else None
        best = versions[row["parent_after"]]
        meta = meta_round(attempts)
        if index > 0 and row.get("decision") == "accepted":
            last_accepted = index
        if previous_best is not None and best["score_mean"] > previous_best:
            last_improved = index
        previous_best = best["score_mean"]
        player = child["efficiency"]["player_tokens"] if child else 0
        cumulative += player + meta["tokens"]
        rejected = ((analysis.get("rejected_since_parent") or {}).get("text")) or ""
        evidence = ((analysis.get("frame_evidence") or {}).get("text")) or ""
        row["measures"] = {
            "candidate": child["version"] if child else None,
            "candidate_score_mean": child["score_mean"] if child else None,
            "candidate_score_std": child.get("score_std") if child else None,
            "candidate_efficiency": child["efficiency"] if child else None,
            "candidate_harness_size": child.get("harness_size") if child else None,
            "decision": row.get("decision"),
            "accepted": row.get("decision") == "accepted",
            "gate_reason": ((child or {}).get("gate") or {}).get("reason"),
            "best_so_far": {"version": best["version"], "score_mean": best["score_mean"],
                            "gate_mean": best.get("gate_mean"), "efficiency": best["efficiency"]},
            "best_harness_size": best.get("harness_size"),
            "meta": meta,
            "edits": edits_round(attempts),
            "meta_input": {"chars": meta["input_chars_max"], "rejected_section_chars": len(rejected),
                           "frame_evidence_chars": len(evidence)},
            "player_tokens": player,
            "meta_tokens": meta["tokens"],
            "run_tokens_cumulative": cumulative,
            "last_accepted_round": last_accepted,
            "last_improvement_round": last_improved,
            "wall_s": round_wall_s(completed, index),
        }
        if any(fix_f.flags(cfg).values()):
            row["measures"]["fix_f"] = fix_f.round_measures(attempts, analysis)
        if any(fix_g.flags(cfg).values()):
            row["measures"]["fix_g"] = fix_g.round_measures(attempts, analysis)
    archive["summary"] = run_summary(archive, cfg, state)
    return archive


def _block(archive: dict[str, Any], first: int, last: int) -> dict[str, Any]:
    versions = {v["version"]: v for v in archive["versions"]}
    rows = {r["round"]: r for r in archive["rounds"]}
    played = [rows[k] for k in range(first, last + 1) if k in rows]
    out: dict[str, Any] = {"rounds": [first, last], "rounds_played": [r["round"] for r in played],
                           "complete": len(played) == last - first + 1}
    if (first - 1) not in rows or not played:
        return out
    start = versions[rows[first - 1]["parent_after"]]
    end = versions[played[-1]["parent_after"]]
    measures = [r.get("measures") or {} for r in played]
    player = sum(int(m.get("player_tokens") or 0) for m in measures)
    meta = sum(int(m.get("meta_tokens") or 0) for m in measures)
    gain = round(end["score_mean"] - start["score_mean"], 4)
    tpc_start = (start.get("efficiency") or {}).get("tokens_per_clear")
    tpc_end = (end.get("efficiency") or {}).get("tokens_per_clear")
    drops: Counter = Counter()
    for m in measures:
        drops.update((m.get("edits") or {}).get("dropped_by_check") or {})
    def levels(entry: dict[str, Any]) -> dict[str, Any]:  # #23
        lv = (entry.get("efficiency") or {}).get("levels")
        return {} if not lv else {"levels_cleared": lv["levels_cleared"],
                                  "tokens_per_level_cleared": lv["tokens_per_level_cleared"],
                                  "level1_clears": lv["level1"]["clears"]}

    out |= {
        "best_before": {"version": start["version"], "score_mean": start["score_mean"], "tokens_per_clear": tpc_start,
                        **levels(start)},
        "best_after": {"version": end["version"], "score_mean": end["score_mean"], "tokens_per_clear": tpc_end,
                       **levels(end)},
        "gain": gain,
        "tokens_per_clear_change": (tpc_end - tpc_start) if tpc_start is not None and tpc_end is not None else None,
        "player_tokens": player,
        "meta_tokens": meta,
        "run_tokens": player + meta,
        "wall_s": round(sum(float(m.get("wall_s") or 0.0) for m in measures), 1),
        "gain_per_1m_tokens": round(gain / ((player + meta) / 1e6), 4) if player + meta else None,
        "accepted": sum(1 for r in played if r.get("decision") == "accepted"),
        "edits_proposed": sum(int((m.get("edits") or {}).get("proposed") or 0) for m in measures),
        "edits_dropped": sum(int((m.get("edits") or {}).get("dropped") or 0) for m in measures),
        "dropped_by_check": dict(drops),
    }
    return out


def block_bounds(cfg: dict[str, Any], total_rounds: int) -> list[tuple[int, int]]:
    """Blocks of rounds between the snapshots: #18 (5, 10) -> 1-5, 6-10; #23
    (5, 10, 15, 20) -> 1-5, 6-10, 11-15, 16-20. Rounds after the last
    snapshot are one more block."""
    ends = sorted({int(s) for s in cfg.get("snapshots") or [5] if 0 < int(s) < total_rounds}) + [total_rounds]
    out, first = [], 1
    for end in ends:
        if end >= first:
            out.append((first, end))
            first = end + 1
    return out


def run_summary(archive: dict[str, Any], cfg: dict[str, Any], state: dict[str, Any] | None = None) -> dict[str, Any]:
    rounds = sorted(archive["rounds"], key=lambda r: r["round"])
    total_rounds = int(cfg.get("rounds") or (rounds[-1]["round"] if rounds else 0))
    measures = [r.get("measures") or {} for r in rounds]
    last = measures[-1] if measures else {}
    return {
        "rounds_played": [r["round"] for r in rounds],
        "blocks": {f"rounds {a}-{b}": _block(archive, a, b) for a, b in block_bounds(cfg, total_rounds)},
        "plateau_start": plateau_start(rounds),
        "plateau_window": PLATEAU_WINDOW,
        "last_accepted_round": last.get("last_accepted_round"),
        "last_improvement_round": last.get("last_improvement_round"),
        "player_tokens": sum(int(m.get("player_tokens") or 0) for m in measures),
        "meta_tokens": sum(int(m.get("meta_tokens") or 0) for m in measures),
        "wall_s_stages": round(sum(float(m.get("wall_s") or 0.0) for m in measures), 1),
        "time_used_s": (state or {}).get("time_used_s"),
        "snapshots": dict(archive.get("snapshots") or {}),
    }
