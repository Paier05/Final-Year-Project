"""Stage 1 · Analyze: trajectories + old harness -> a report for Propose.

Inputs are the parent version's episodes (its trajectories and frames) and the
archive, which carries the lineage: what earlier rounds tried and whether it
was accepted. The report has the two things the issue names -- skill stats and
inline-helper usage -- plus what Propose needs to act on them:

- per-episode outcome, score, action mix and final notes;
- skill stats: calls, errors, last error, episodes used in, and lifetime usage
  across every evaluated version that carried the same source;
- inline helpers: functions the player wrote in its own cells, grouped by body
  (so the same helper under two names is one group), with how many episodes
  defined it and how often it was called;
- what each action actually did, measured from the saved frames with #8's
  generic rigid-translation detector (no game-specific colour roles);
- the most common cell errors;
- a short excerpt of the best and worst episodes.

Issue #12: episodes arrive scored by goal progress (evolve/goal_score.py),
and the report says which goal parts failed at each episode's best state
("2 moves from the goal square; rotation WRONG"), as the issue asks. #9 kept
the evaluator's internals out of the report. This one tells the Meta LLM which
conditions the goal has (position, rotation, shape, colour), but not where
the goal is.

Issue #14: the report gains a Frame evidence section (evolve/frame_evidence.py):
where the player's block went and what else changed on screen, measured from
the saved frames only. It is observations, with no game facts added and no
advice; the full per-step table is written next to each trajectory.

Issue #15: on a game whose scorer does not disclose its parts (ft09, vc33;
scorer/__init__.py), episodes carry their score only: no goal parts, no
failure line, no parts summary. The parts would describe the game.
Issue #18: the caller can say so for ls20 too (`disclose`, from the config's
`score.disclose_parts`; scorer.parts_disclosed).

Issue #17 (Fix B), with `clear_block`: every cleared episode's digest gets a
"how_the_clear_happened" block (evolve/clear_block.py) right before its final
notes, so the Meta LLM reads what happened before what the player believed.
And nothing in the report shows the board of the attempt that cleared: the
frame evidence leaves out the clearing step and the cell values after the
last restart, and an excerpt of a cleared episode leaves out the player's
reply and output from that attempt. Without `clear_block` the report is #16's.

Issue #20 (Fix C, C2), with `labels`: the episodes' notes and "How the clear
happened" blocks leave the episode digests. They go to `episode_sections`
(evolve/fix_c.py): per episode, the measured facts (the block, then the
episode's part-A lines of the frame evidence) under one fixed label, then the
notes, verbatim, under another. The latest rejected child's episodes get
their part-A lines from their own frames. Without `labels` the report is
#17's.

Issue #22 (Fix D, D1), with `region_dependence` / `region_sentence`: the
frame evidence's regular regions get measured lines (evolve/frame_evidence.py)
and the fixed D1c sentence. Without them the report is #20's.
"""

from __future__ import annotations

import hashlib
import os
import re
from collections import Counter, defaultdict
from typing import Any

import numpy as np

from evolve import clear_block as clear_mod
from evolve import fix_c, fix_d
from evolve import frame_evidence, levels
from evolve.action_loop import load_frames, read_records
from evolve.goal_score import PARTS, describe_failure
from evolve.harness import Harness
from evolve.replay import tool_calls
from learning.mine import _translation
from scorer import discloses_parts


def source_hash(source: str) -> str:
    return hashlib.sha1(source.strip().encode("utf-8")).hexdigest()[:12]


def _translation_between(before: np.ndarray, after: np.ndarray) -> tuple[int, int] | None:
    if before.shape != after.shape:
        return None
    rows, cols = np.nonzero(before != after)
    if rows.size == 0:
        return None
    cells = [
        {"row": int(r), "col": int(c), "from": int(before[r, c]), "to": int(after[r, c])}
        for r, c in zip(rows, cols)
    ]
    return _translation({"frame_diff": {"changed": cells, "truncated": False}})


def action_effects(episodes: list[dict[str, Any]]) -> dict[str, Any]:
    """Per action: how often it changed nothing, and its most common rigid move."""
    stats: dict[str, Counter] = defaultdict(Counter)
    totals: Counter = Counter()
    for episode in episodes:
        frames = load_frames(episode["frames"])
        for record in tool_calls(episode["records"]):
            for item in record.get("actions") or []:
                name = item["action"]
                totals[name] += 1
                if item.get("level_change"):  # #23: two levels' screens, not compared
                    stats[name]["level change"] += 1
                    continue
                if not item.get("n_changed"):
                    stats[name]["no change"] += 1
                    continue
                move = _translation_between(
                    np.asarray(frames[item["frame_before"]]),
                    np.asarray(frames[item["frame_after"]]),
                )
                stats[name][f"rigid move (drow={move[0]}, dcol={move[1]})" if move else "other change"] += 1
    out = {}
    for name in sorted(totals):
        top = stats[name].most_common(3)
        out[name] = {
            "n": totals[name],
            "effects": [{"effect": label, "share": round(n / totals[name], 2)} for label, n in top],
        }
    return out


def skill_stats(
    harness: Harness, episodes: list[dict[str, Any]], archive: list[dict[str, Any]]
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, source in sorted(harness.skills.items()):
        calls = errors = shadowed = 0
        used_in: set[int] = set()
        last_error = None
        for episode in episodes:
            for record in tool_calls(episode["records"]):
                n = int((record.get("skill_calls") or {}).get(name, 0))
                calls += n
                errors += int((record.get("skill_errors") or {}).get(name, 0))
                if n:
                    used_in.add(episode["episode"])
                    if (record.get("skill_errors") or {}).get(name):
                        last_error = record.get("error")
                if name in (record.get("shadowed_skills") or []):
                    shadowed += 1
        # Lifetime: every evaluated version that carried this exact source.
        digest = source_hash(source)
        life_episodes = life_calls = 0
        for entry in archive:
            usage = (entry.get("skill_usage") or {}).get(name)
            if usage and usage.get("source_hash") == digest:
                life_episodes += int(entry.get("n_episodes") or 0)
                life_calls += int(usage.get("calls") or 0)
        out[name] = {
            "calls": calls,
            "errors": errors,
            "episodes_used": len(used_in),
            "last_error": last_error,
            "times_redefined_by_player": shadowed,
            "lifetime_episodes": life_episodes,
            "lifetime_calls": life_calls,
            "source_hash": digest,
        }
    return out


def inline_helpers(harness: Harness, episodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for episode in episodes:
        current: dict[str, str] = {}  # name -> key of its latest definition
        for record in tool_calls(episode["records"]):
            for item in record.get("inline_helpers_defined") or []:
                if item["name"] in harness.skills:
                    continue  # re-definitions of skills are counted in skill stats
                current[item["name"]] = item["key"]
                group = groups.setdefault(
                    item["key"],
                    {"key": item["key"], "names": Counter(), "episodes": set(),
                     "turns_defined": 0, "calls": 0, "sources": Counter()},
                )
                group["names"][item["name"]] += 1
                group["episodes"].add(episode["episode"])
                group["turns_defined"] += 1
                group["sources"][item["source"]] += 1
            for name, n in (record.get("inline_helper_calls") or {}).items():
                key = current.get(name)
                if key in groups:
                    groups[key]["calls"] += int(n)
    out = []
    for group in groups.values():
        name = group["names"].most_common(1)[0][0]
        source = group["sources"].most_common(1)[0][0]
        out.append(
            {
                "name": name,
                "other_names": sorted(set(group["names"]) - {name}),
                "key": group["key"],
                "episodes_defined": len(group["episodes"]),
                "turns_defined": group["turns_defined"],
                "calls": group["calls"],
                "n_lines": len(source.splitlines()),
                "source": source,
            }
        )
    out.sort(key=lambda g: (-g["episodes_defined"], -g["calls"], g["name"]))
    return out


def common_errors(episodes: list[dict[str, Any]], top: int = 8) -> list[dict[str, Any]]:
    counter: Counter = Counter()
    for episode in episodes:
        for record in tool_calls(episode["records"]):
            error = record.get("error")
            if error:
                counter[re.sub(r"\(line \d+\)", "", error).strip()[:200]] += 1
    return [{"error": e, "count": n} for e, n in counter.most_common(top)]


def _run_length(actions: list[str]) -> str:
    out: list[str] = []
    for action in actions:
        short = action.replace("ACTION", "A")
        if out and out[-1].split("x")[0] == short:
            count = int(out[-1].split("x")[1]) + 1
            out[-1] = f"{short}x{count}"
        else:
            out.append(f"{short}x1")
    return " ".join(out)


def episode_digest(episode: dict[str, Any], disclose_parts: bool = True,
                   clear_lines: list[str] | None = None, labelled: bool = False) -> dict[str, Any]:
    records = tool_calls(episode["records"])
    actions = [a["action"] for r in records for a in (r.get("actions") or [])]
    zero_action_turns = sum(1 for r in records if not r.get("actions"))
    counts = Counter(actions)
    goal = episode.get("goal") or {}
    cost = episode.get("cost") or {}
    parts = ({"goal_parts": goal.get("parts"), "goal_failure": describe_failure(goal) if goal else None}
             if disclose_parts else {})
    digest = {
        "episode": episode["episode"],
        "seed": episode.get("seed"),
        "score": episode["score"],
        **parts,
        "cost": cost.get("cost"),
        "gate_score": episode.get("gate_score"),
        "tokens": cost.get("tokens"),
        "llm_calls": cost.get("llm_calls"),
        "solved": episode["solved"],
        "steps_to_clear": episode.get("steps_to_clear"),
        "end_reason": episode["end_reason"],
        "actions_used": episode["actions_used"],
        "turns": len(records),
        "turns_with_no_action": zero_action_turns,
        "cell_errors": sum(1 for r in records if r.get("error")),
        "parse_failures": sum(1 for r in records if r.get("parse_failure")),
        "action_counts": dict(sorted(counts.items())),
        "action_sequence": _run_length(actions)[:600],
        "final_notes": fix_c.final_notes(records),
    }
    if "level1_score" in episode:  # #23: past Level 1
        notes = digest.pop("final_notes")
        digest |= {
            "level1_score": episode["level1_score"],
            "levels_after_level1": episode["levels_after_level1"],
            "levels_completed": episode.get("levels_completed"),
            "highest_level": episode.get("highest_level"),
            "level_clears": episode.get("level_clears"),
            "level_changes": [f"step {c['step']}: {c['text']}" for c in levels.changes(episode["records"])],
            "per_level": {k: {f: v[f] for f in ("actions", "turns", "tokens", "game_overs", "resets")}
                          for k, v in sorted((episode.get("per_level") or {}).items(), key=lambda kv: int(kv[0]))},
            "final_notes": notes,
        }
    if labelled:  # #20: the notes and the block are in the episode sections
        del digest["final_notes"]
        return digest
    if clear_lines is not None:  # #17: right before the notes
        notes = digest.pop("final_notes")
        digest["how_the_clear_happened"] = clear_lines
        digest["final_notes"] = notes
    return digest


def excerpt(episode: dict[str, Any], n_turns: int = 2, max_chars: int = 1400) -> list[dict[str, Any]]:
    out = []
    for record in tool_calls(episode["records"])[-n_turns:]:
        out.append(
            {
                "turn": record["turn"],
                "reply": (record.get("reply") or "")[:max_chars],
                "actions": [f"{a['action']} -> {a['effect']}" for a in record.get("actions") or []],
                "error": record.get("error"),
                "stdout": (record.get("stdout") or "")[:400],
            }
        )
    return out


def goal_parts_summary(episodes: list[dict[str, Any]]) -> dict[str, Any]:
    """Across the version's episodes: how often each goal part was met at the
    best state, and how often rotation was ever matched."""
    scored = [e for e in episodes if e.get("goal")]
    if not scored:
        return {}
    n = len(scored)
    out: dict[str, Any] = {
        "parts_mean_at_best_state": {
            p: round(sum(e["goal"]["parts"][p] for e in scored) / n, 4) for p in PARTS
        },
        "failing_at_best_state": {
            p: f"{sum(1 for e in scored if p in e['goal']['failing_parts'])}/{n} episodes" for p in PARTS
        },
        "rotation_ever_matched": f"{sum(1 for e in scored if e['goal']['ever']['rotation_matched'])}/{n} episodes",
        "closest_moves_to_goal_while_rotation_shape_colour_matched": [
            e["goal"]["ever"]["closest_moves_to_goal_attributes_matched"] for e in scored
        ],
        "closest_moves_to_goal_any_state": [e["goal"]["ever"]["closest_moves_to_goal"] for e in scored],
    }
    return out


def load_episodes(entry: dict[str, Any]) -> list[dict[str, Any]]:
    episodes = []
    for item in entry["episodes"]:
        episode = dict(item)
        episode["records"] = read_records(item["trajectory"])
        episodes.append(episode)
    return episodes


def frame_evidence_section(version: str, episodes: list[dict[str, Any]],
                           clears: dict[Any, dict[str, Any]] | None = None,
                           dependence: bool = False, sentence: bool = False,
                           per_level: bool = False) -> dict[str, Any]:
    """The Frame evidence section for one version's episodes: the rendered
    text the Meta LLM reads, the data behind it, and the per-step files.
    `clears` (#17): per seed, {"step": the clearing step, "after": the last
    restart's step, or 0}. `dependence` and `sentence`: #22's D1 and D1c.
    `per_level` (#23): see per_level_section."""
    if per_level:
        return per_level_section(version, episodes, dependence, sentence)
    clears = clears or {}
    evidence = frame_evidence.build([
        {"seed": e.get("seed", e["episode"]), "records": e["records"], "frames": load_frames(e["frames"]),
         **({"clear": clears[e.get("seed", e["episode"])]} if e.get("seed", e["episode"]) in clears else {})}
        for e in episodes
    ], dependence=dependence, sentence=fix_d.REGION_SENTENCE if sentence else None)
    files = frame_evidence.write_per_step(
        evidence, {e.get("seed", e["episode"]): e["trajectory"] for e in episodes}
    )
    section = {k: v for k, v in evidence.items() if k != "per_step"}
    section["text"] = frame_evidence.render(evidence, version)
    section["per_step_files"] = files
    return section


def per_level_section(version: str, episodes: list[dict[str, Any]],
                      dependence: bool = False, sentence: bool = False) -> dict[str, Any]:
    """#23: the frame evidence once per level. Each episode is split at its
    level changes (evolve/levels.py) and each level's evidence is built from
    that level's actions only, so one level's screen is never compared with
    another's. An action that changed the level is left out of both and shown
    as "level cleared at step N". The top-level keys are Level 1's (as
    before); `levels` holds every level's; `text` is all of them in order.
    Per-step files: Level 1's as before, later levels' with ".levelN"."""
    loaded = []
    for e in episodes:
        seed = e.get("seed", e["episode"])
        loaded.append((seed, e, levels.split(e["records"]), load_frames(e["frames"])))
    numbers = sorted({n for _seed, _e, parts, _f in loaded for n in parts})
    sections: dict[str, dict[str, Any]] = {}
    texts = []
    for level in numbers:
        mine = [(seed, e, parts[level], frames) for seed, e, parts, frames in loaded if level in parts]
        evidence = frame_evidence.build([{"seed": seed, "records": records, "frames": frames}
                                         for seed, _e, records, frames in mine],
                                        dependence=dependence,
                                        sentence=fix_d.REGION_SENTENCE if sentence else None)
        cleared = [{"seed": seed, "step": c["step"]} for seed, e, _r, _f in mine
                   for c in levels.clears(e["records"]) if c["level"] == level]
        if cleared:
            evidence["cleared"] = cleared
        evidence["level"] = level
        suffix = "" if level == 1 else f".level{level}"
        files = frame_evidence.write_per_step(evidence, {
            seed: os.path.splitext(e["trajectory"])[0] + suffix + ".jsonl" for seed, e, _r, _f in mine})
        section = {k: v for k, v in evidence.items() if k != "per_step"}
        section["text"] = frame_evidence.render(evidence, f"{version}, Level {level}")
        section["per_step_files"] = files
        sections[str(level)] = section
        texts.append(section["text"])
    out = dict(sections["1"]) if "1" in sections else {}
    out["levels"] = sections
    out["text"] = "\n\n".join(texts)
    return out


def run_bars(entries: list[dict[str, Any]]) -> list[tuple[int, int, int, int]]:
    """#17: the bar(s), from every episode of the run so far (each trajectory once)."""
    seen: set[str] = set()
    episodes = []
    for entry in entries:
        for item in entry.get("episodes") or []:
            if item["trajectory"] in seen or not os.path.exists(item["trajectory"]):
                continue
            seen.add(item["trajectory"])
            episodes.append({"records": read_records(item["trajectory"]), "frames": item["frames"]})
    return clear_mod.bar_regions(episodes)


def clear_blocks(entry: dict[str, Any], episodes: list[dict[str, Any]],
                 bars: list[tuple[int, int, int, int]]) -> dict[Any, dict[str, Any]]:
    """#17: the "How the clear happened" block of each cleared episode of one
    version, by episode number."""
    out = {}
    for episode in episodes:
        made = clear_mod.block(episode, bars, entry.get("round"), entry["version"]) if episode.get("solved") else None
        if made is not None:
            out[episode["episode"]] = made
    return out


def _excerpt(episode: dict[str, Any], blocks: dict[Any, dict[str, Any]]) -> list[dict[str, Any]]:
    turns = excerpt(episode)
    made = blocks.get(episode["episode"])
    return clear_mod.hide_excerpt(turns, episode["records"], made["facts"]) if made else turns


def _section_entries(version: str, episodes: list[dict[str, Any]], blocks: dict[Any, dict[str, Any]],
                     evidence: dict[str, Any]) -> list[dict[str, Any]]:
    """#20: each episode's measured facts and notes, for the episode sections."""
    out = []
    for episode in episodes:
        lines, steps = frame_evidence.episode_lines(evidence, episode.get("seed", episode["episode"]))
        made = blocks.get(episode["episode"])
        if made:  # the clearing step is left out of part A, but the block names it
            steps = max(steps, int(made["facts"]["clear_step"]))
        out.append(fix_c.entry(version, episode, (made or {}).get("lines"), lines, steps,
                               fix_c.final_notes(tool_calls(episode["records"]))))
    return out


def _child_evidence(episodes: list[dict[str, Any]], blocks: dict[Any, dict[str, Any]]) -> dict[str, Any]:
    """#20: the frame evidence of a rejected child's episodes (its part A is
    what the episode sections use), with #17's handling of the clears."""
    return frame_evidence.build([
        {"seed": e.get("seed", e["episode"]), "records": e["records"], "frames": load_frames(e["frames"]),
         **({"clear": {"step": blocks[e["episode"]]["facts"]["clear_step"],
                       "after": blocks[e["episode"]]["facts"]["final_attempt"][0]}}
            if e["episode"] in blocks else {})}
        for e in episodes
    ])


def _block_rows(entry: dict[str, Any], episodes: list[dict[str, Any]],
                blocks: dict[Any, dict[str, Any]]) -> list[dict[str, Any]]:
    seeds = {e["episode"]: e.get("seed") for e in episodes}
    return [{"version": entry["version"], "round": entry.get("round"), "seed": seeds[n], **made}
            for n, made in blocks.items()]


def analyze(
    parent: Harness, parent_entry: dict[str, Any], archive: list[dict[str, Any]],
    extra_entries: list[dict[str, Any]] | None = None, game: str | None = None,
    clear_block: bool = False, labels: bool = False,
    region_dependence: bool = False, region_sentence: bool = False,
    disclose: bool | None = None,
) -> dict[str, Any]:
    """Build the round's report. `extra_entries` = recent rejected children,
    whose episodes are summarised (not mined) so Propose sees what failed.
    `game` picks whether goal parts may be shown (#15; None = ls20's rule).
    `clear_block` adds #17's "How the clear happened" blocks. `labels` (#20)
    moves the notes and the blocks into per-episode sections.
    `region_dependence` and `region_sentence` (#22, D1 and D1c) add the
    measured lines under each regular region of the frame evidence.
    `disclose` (#18) overrides the game's rule when given."""
    if disclose is None:
        disclose = discloses_parts(game)
    episodes = load_episodes(parent_entry)
    # #23: episodes played past Level 1 carry a Level-1 score of their own
    past_level1 = any("level1_score" in e for e in episodes)
    ranked = sorted(episodes, key=lambda e: e["score"])
    bars: list[tuple[int, int, int, int]] = []
    blocks: dict[Any, dict[str, Any]] = {}
    if clear_block:
        bars = run_bars(list(archive) + [parent_entry] + list(extra_entries or []))
        blocks = clear_blocks(parent_entry, episodes, bars)
    clears = {e.get("seed", e["episode"]): {"step": blocks[e["episode"]]["facts"]["clear_step"],
                                             "after": blocks[e["episode"]]["facts"]["final_attempt"][0]}
              for e in episodes if e["episode"] in blocks}
    block_rows = _block_rows(parent_entry, episodes, blocks)
    history = [
        {
            "version": e["version"],
            "parent": e.get("parent"),
            "round": e["round"],
            "score_mean": e.get("score_mean"),
            "score_worst": e.get("score_worst"),
            "cost_mean": e.get("cost_mean"),
            "gate_mean": e.get("gate_mean"),
            "clear_rate": e.get("clear_rate"),
            "decision": (e.get("gate") or {}).get("decision", "baseline"),
            "gate_reason": (e.get("gate") or {}).get("reason"),
            "edits": [
                {"source": x.get("source"), "what": x.get("what"), "rationale": (x.get("rationale") or "")[:200]}
                for x in e.get("edits_accepted") or []
            ],
            "dropped_at_validate": [
                {"what": x.get("what"), "why": x.get("reason")}
                for x in e.get("edits_dropped") or []
            ],
        }
        for e in archive
    ]
    rejected = []
    groups = []
    for entry in extra_entries or []:
        child = load_episodes(entry)
        child_blocks = clear_blocks(entry, child, bars) if clear_block else {}
        block_rows += _block_rows(entry, child, child_blocks)
        rejected.append(
            {
                "version": entry["version"],
                "score_mean": entry.get("score_mean"),
                "gate": entry.get("gate"),
                "episodes": [episode_digest(e, disclose, (child_blocks.get(e["episode"]) or {}).get("lines"),
                                            labels)
                             for e in child],
            }
        )
        if labels:
            groups.append({"version": entry["version"], "rejected": True, "entries": _section_entries(
                entry["version"], child, child_blocks, _child_evidence(child, child_blocks))})
    evidence = frame_evidence_section(parent.version, episodes, clears, region_dependence, region_sentence,
                                      per_level=past_level1)
    report = {
        "version": parent.version,
        "summary": {k: parent_entry.get(k) for k in
                    ("score_mean", "score_worst", "score_std", "cost_mean", "gate_mean", "gate_worst",
                     "clear_rate", "avg_steps", "avg_steps_to_clear", "tokens_mean", "llm_calls_mean")}
        | ({k: parent_entry.get(k) for k in ("level1_score_mean", "levels_completed_mean", "highest_level_max",
                                              "game_won")} if past_level1 else {}),  # #23
        "goal_parts": goal_parts_summary(episodes) if disclose else {},
        "episodes": [episode_digest(e, disclose, (blocks.get(e["episode"]) or {}).get("lines"), labels)
                     for e in episodes],
        "skill_stats": skill_stats(parent, episodes, archive),
        "inline_helpers": inline_helpers(parent, episodes),
        "action_effects": action_effects(episodes),
        "common_errors": common_errors(episodes),
        "frame_evidence": evidence,
        "excerpts": {
            "best_episode": _excerpt(ranked[-1], blocks) if ranked else [],
            "worst_episode": _excerpt(ranked[0], blocks) if ranked else [],
        },
        "history": history,
        "recent_rejected_children": rejected,
    }
    if labels:
        # The parent's episodes first, then the rejected child's, as in the
        # JSON above. Propose puts the text after the frame evidence.
        groups.insert(0, {"version": parent.version, "rejected": False,
                          "entries": _section_entries(parent.version, episodes, blocks, evidence)})
        report["episode_sections"] = {"groups": groups, "text": fix_c.render(groups)}
    if clear_block:
        # The blocks as data, for the run's reports (Propose leaves this key
        # out of the Meta input: the digests above carry the text).
        report["clear_blocks"] = {
            "bars": [list(b) for b in bars], "blocks": block_rows,
            "excerpt_episodes": {"best_episode": ranked[-1]["episode"] if ranked else None,
                                 "worst_episode": ranked[0]["episode"] if ranked else None},
        }
    return report


def skill_usage_for_entry(harness: Harness, episodes: list[dict[str, Any]]) -> dict[str, Any]:
    """Per-skill usage of one evaluated version, stored in its archive entry."""
    usage = {}
    for name, source in harness.skills.items():
        calls = errors = 0
        for episode in episodes:
            for record in tool_calls(episode["records"]):
                calls += int((record.get("skill_calls") or {}).get(name, 0))
                errors += int((record.get("skill_errors") or {}).get(name, 0))
        usage[name] = {"calls": calls, "errors": errors, "source_hash": source_hash(source)}
    return usage
