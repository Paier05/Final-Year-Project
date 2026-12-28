"""Self-tests for issue #25 (Fix F): `python -m scorer.tests25` (also run by
`python -m evolve.selftest`). No model calls; the games run offline.

1. config: #23's as it ran, plus the 4 h limit, the guard's margin and
   `fix_f`; no control run; Fix B-E off; older configs build the same Meta
   prompt as before.
2. the time guard: with the longest batch at 4 h 05 a part's first batch
   starts; a stage after it that does not fit moves to the next part and the
   run carries on; stages keep longest x 1.5; without the margin (older
   configs) nothing changes.
3. nested calls: a call made from inside another skill counts as a call of the
   part, is recorded as nested, and each action is matched to its calls.
4. F3 on a fixture with cleared and failed levels (1 and 2): every number
   against hand counts; the score split; the section's text and its cap.
5. F1: one entry per distinct skill of the played versions, the ranking, the
   evidence, the cap (sources of the lowest-ranked go first), restoring.
6. F2: the edit's shape, the static check, a compose edit that passes and ones
   that fail (`compose_weaker`), with and without actions, with and without a
   shared cell, with and without matched actions; a delete that leaves a
   part's name in a composed skill.
7. edit sets: an archive import and the compose edit that uses it, in either
   order; the repeat check's exemption and its end when the compose edit fails.
8. the measures of #25.
9. leak test: the new texts for all three games.
10. three rounds of the real loop with a scripted Meta model: a compose edit
   that passes, the archive file after each gate, a rejected version's composed
   skill offered again and imported, the measures, the changelog and a second
   run that changes nothing.
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import tempfile
from typing import Any

import yaml

os.environ.setdefault("OPERATION_MODE", "offline")

from evolve import compose, fix_f, level_split, skill_archive  # noqa: E402
from evolve.action_loop import read_records, run_episode  # noqa: E402
from evolve.analyze import load_episodes, source_hash  # noqa: E402
from evolve.checkpoint import Checkpoint, StopRun  # noqa: E402
from evolve.compose import ComposeChecker  # noqa: E402
from evolve.edits import EditError, normalise  # noqa: E402
from evolve.harness import Harness  # noqa: E402
from evolve.propose import meta_messages  # noqa: E402
from evolve.rejected import RejectedStore, make_entry  # noqa: E402
from evolve.replay import make_env, replay  # noqa: E402
from evolve.seed_v0 import build_v0  # noqa: E402
from evolve.validate import validate  # noqa: E402
from scorer import for_game  # noqa: E402
from scorer.tests import leaks  # noqa: E402

GAMES = ("ls20", "ft09", "vc33")
CONFIG = "config_evolve_25.yaml"


def check(condition: bool, label: str) -> None:
    print(f"  {'ok  ' if condition else 'FAIL'} {label}")
    if not condition:
        raise SystemExit(f"self-test failed: {label}")


def load(path: str, game: str | None = None) -> dict[str, Any]:
    from evolve_run import apply_game

    with open(path, encoding="utf-8") as handle:
        cfg = yaml.safe_load(handle)
    if game:
        apply_game(cfg, game)
    return cfg


# ---------------------------------------------------------------------------
# 1. config
# ---------------------------------------------------------------------------


def config_checks() -> None:
    print("config: #23's as it ran, plus Fix F (#25)")
    new, old = load(CONFIG), load("config_evolve_23.yaml")
    same = sorted(k for k in old if k not in {"experiment", "budget", "checkpoint", "final_check", "control"}
                  and new.get(k) != old[k])
    check(not same and set(old) - set(new) == {"control"} and set(new) - set(old) == {"fix_f"},
          f"everything else is #23's, no control run ({same or 'no other key differs'})")
    check(new["budget"] == old["budget"] | {"wall_clock_s": 14400}, "the budget differs in the time limit only: 4 h")
    check(new["checkpoint"] == old["checkpoint"] | {"episode_margin_min": 15}, "the time guard gets the 15 min margin")
    check(new["final_check"] == old["final_check"] | {"root": "runs/final_check_v10"}, "the final check's own folder")
    check(all(fix_f.flags(new).values()) and not any(fix_f.flags(old).values()), "Fix F on; off in #23's config")
    check(not any(k in new for k in ("analyze", "fix_c", "fix_d", "fix_e")), "Fix B, C, D and E off (not set)")
    with open("cluster/job_v10.sh", encoding="utf-8") as handle:
        job = handle.read()
    with open("cluster/job_smoke_v10.sh", encoding="utf-8") as handle:
        smoke = handle.read()
    check("config_evolve_25.yaml" in job and "--rounds 15" in job and "-v10" in job and "final_check" in job
          and "EVO_ROUND0_OK=1" in job and "ls20:ft09:vc33" in job and "control" not in job
          and "config_evolve_25.yaml" in smoke and "evolve.selftest" in smoke,
          "the job scripts run config_evolve_25 (run, final check, smoke); time-limit endings accepted")


# ---------------------------------------------------------------------------
# 2. the time guard
# ---------------------------------------------------------------------------


def _part(root: str, cfg: dict[str, Any], at: list[float]) -> Checkpoint:
    guard = cfg["checkpoint"]
    return Checkpoint(root, cfg, time_limit_s=guard["job_time_limit_min"] * 60, stop_by_s=guard["stop_by_min"] * 60,
                      factor=guard["factor"], log=lambda _m: None, clock=lambda: at[0])


def _starts(part: Checkpoint, kind: str) -> str:
    try:
        part.check_start(kind, kind)
        return ""
    except StopRun as stop:
        return stop.reason


def long_job_checks(root: str, cfg: dict[str, Any]) -> None:
    """The 48-hour job of a run whose config says 360 / 340 min."""
    from evolve_run import job_limits

    check(job_limits(cfg, 360, 0) == (360.0, 340.0) and job_limits(cfg, 2880, 0) == (2880.0, 340.0),
          "without --stop-by-min the config's 340 min stay the stop time, whatever the time limit")
    check(job_limits(cfg, 2880, 0, 2860) == (2880.0, 2860.0) and job_limits(cfg, 2880, 100, 2860) == (2780.0, 2760.0)
          and job_limits(cfg, 100, 0, 2860) == (100.0, 100.0),
          "--stop-by-min replaces it, less the minutes used before, never later than the limit")
    with open(os.path.join("cluster", "job_v10.sh"), encoding="utf-8") as handle:
        script = handle.read()
    asked = int(re.search(r"#SBATCH --time=(\d+)", script).group(1))
    limit, stop = (int(x) for x in re.search(r"--time-limit-min (\d+) --stop-by-min (\d+)", script).groups())
    check(asked == limit and stop == limit - 20 and script.count("--resume $LIMITS") == 2,
          f"cluster/job_v10.sh passes its own --time ({asked} min) and a stop {limit - stop} min before it")
    minute, at = 60.0, [0.0]
    limit_min, stop_min = job_limits(cfg, limit, 0, stop)
    part = Checkpoint(tempfile.mkdtemp(prefix="t25g_", dir=root), cfg, time_limit_s=limit_min * 60,
                      stop_by_s=stop_min * 60, factor=cfg["checkpoint"]["factor"], log=lambda _m: None,
                      clock=lambda: at[0])
    part.episode_done(1, 1, 242 * minute, [1])  # as measured in parts 1 and 2
    batches = 0
    while not _starts(part, "episode"):
        batches += 1
        at[0] += 246 * minute  # a round of parts 1 and 2: 4 h 05-06
    check(batches == 11 and at[0] < stop * minute,
          f"a 48-hour job holds 11 full rounds, then stops by itself after {at[0] / 3600:.1f} h ({batches})")


def guard_checks() -> None:
    print("the time guard with 4 h episodes (#25)")
    saved = os.environ.pop("SLURM_JOB_START_TIME", None)
    root = tempfile.mkdtemp(prefix="t25g_")
    try:
        cfg, minute = load(CONFIG, "ls20"), 60.0
        at = [0.0]
        first = _part(root, cfg, at)
        check(not _starts(first, "episode"), "the first batch of the run starts")
        at[0] = 245 * minute  # the batch took 4 h 05
        first.episode_done(0, 1, 245 * minute, [1])
        first.stage_done(0, "validate", 70 * minute)
        why = _starts(first, "episode")
        check("260 min" in why and "+ 15 min" in why, "no second batch in the same part (245 + 15 = 260 min needed)")
        why = _starts(first, "validate")
        check("105 min" in why and "x 1.5" in why,
              "a stage of 70 min needs 70 x 1.5 = 105 min, not 85: with 95 min left it moves to the next part")
        check(not _starts(first, "gate"), "a short stage still runs after the batch")
        first.finish("paused", why)
        at[0] = 0.0
        second = _part(root, cfg, at)
        check(second.resumed and not _starts(second, "validate"), "the next part starts that stage")
        at[0] = 70 * minute
        check(not _starts(second, "episode"),
              "and then a batch: with the longest at 4 h 05, 260 min fit into the 270 left")
        at[0] = 81 * minute
        check(bool(_starts(second, "episode")), "but not when only 259 min are left")
        at[0] = 0.0
        plain = copy.deepcopy(cfg)
        del plain["checkpoint"]["episode_margin_min"]
        check("x 1.5" in _starts(_part(root, plain, at), "episode"),
              "without the margin (older configs) that batch would never start again: 367 min needed")
        short = _part(tempfile.mkdtemp(prefix="t25g_", dir=root), cfg, at)
        short.episode_done(0, 1, 20 * minute, [1])
        at[0] = 309 * minute
        check(not _starts(short, "episode"), "a short batch keeps the smaller rule: 20 x 1.5 = 30 min, not 35")
        long_job_checks(root, cfg)
    finally:
        shutil.rmtree(root, ignore_errors=True)
        if saved is not None:
            os.environ["SLURM_JOB_START_TIME"] = saved


# ---------------------------------------------------------------------------
# A small ls20 episode with skills that act and skills that read
# ---------------------------------------------------------------------------

GO = 'def {name}():\n    """Take action {a} once."""\n    return action({a})\n'
PARTS = {  # up and right both move the player from the states of CELLS
    "go_a": GO.format(name="go_a", a=1),
    "go_b": GO.format(name="go_b", a=4),
    "count_seen": 'def count_seen(c=12):\n    """Number of cells of colour c."""\n    return int((grid() == c).sum())\n',
    "first_seen": ('def first_seen(c=12):\n    """First cell of colour c, or None."""\n'
                   '    rs, cs = np.nonzero(grid() == c)\n    return (int(rs[0]), int(cs[0])) if len(rs) else None\n'),
}
NESTING = 'def go_both():\n    """go_a, then go_b."""\n    go_a()\n    return go_b()\n'
CELLS = ["go_a()\ngo_b()", "print(count_seen(), first_seen())", "go_a()\ngo_b()\naction(1)",
         "print(count_seen())\naction(2)", "go_a()", "print(first_seen(), count_seen(3))\ngo_b()"]


def small_cfg() -> dict[str, Any]:
    cfg = load(CONFIG, "ls20")
    cfg["budget"] |= {"max_actions": 40, "wall_clock_s": 600}
    return cfg


def harness_with(cfg: dict[str, Any], skills: dict[str, str], version: str = "vP") -> Harness:
    base = build_v0(cfg["v0_drop_prompts"], cfg["v0_task"])
    return Harness(version, None, 0, dict(base.prompts), list(base.steps), dict(base.skills) | skills)


def play(cfg: dict[str, Any], harness: Harness, cells: list[str], root: str, seed: int) -> dict[str, Any]:
    from scorer.tests23 import CellPlayer

    cfg = copy.deepcopy(cfg)
    cfg["budget"]["max_turns"] = len(cells)
    outcome = run_episode(env=make_env(cfg["game"], seed=seed), client=CellPlayer(cells), harness=harness,
                          round_index=0, episode=seed, seed=seed, cfg=cfg, traj_root=os.path.join(root, "t"),
                          frame_root=os.path.join(root, "f"), log=lambda _m: None,
                          probe=for_game(cfg["game"]).read_state)
    return outcome.as_dict() | {"score": 0.0, "level1_score": 0.0}


def nested_checks(root: str) -> None:
    print("calls from inside another skill (#25)")
    cfg = small_cfg()
    harness = harness_with(cfg, PARTS | {"go_both": NESTING})
    cells = ["go_both()\ngo_a()", "go_both()", "try:\n    go_both(1)\nexcept TypeError:\n    pass\ngo_b()"]
    row = play(cfg, harness, cells, os.path.join(root, "nested"), 1)
    turns = [r for r in read_records(row["trajectory"]) if r.get("type") == "tool_call"]
    check(turns[0]["skill_calls"] == {"go_both": 1, "go_a": 2, "go_b": 1}
          and turns[0]["skill_calls_nested"] == {"go_a": 1, "go_b": 1},
          "a composed skill's inner calls count as calls of the parts (go_a 2, go_b 1), one each marked nested")
    check(turns[2]["skill_calls"] == {"go_both": 1, "go_b": 1} and "skill_calls_nested" not in turns[2]
          and turns[2]["skill_errors"] == {"go_both": 1}, "a composed skill that fails leaves no false nesting behind")
    done = replay(read_records(row["trajectory"]), harness, cfg)
    check(all(done.reproduced) and [(e["skill"], e["depth"], e["first"], e["last"]) for e in done.turn_events[0]]
          == [("go_both", 0, 1, 2), ("go_a", 1, 1, 1), ("go_b", 1, 2, 2), ("go_a", 0, 3, 3)],
          "replay matches each action to the calls it was taken in")
    seen = level_split.cells(read_records(row["trajectory"]))
    check(seen[1]["calls"]["go_a"] == 1 and seen[1]["nested"] == {"go_a": 1, "go_b": 1} and seen[1]["at"] == 4,
          "F3 reads the same counts from the trajectory")


# ---------------------------------------------------------------------------
# 4. F3 on a fixture
# ---------------------------------------------------------------------------

SKILL = 'def {name}():\n    """{doc}"""\n    return {value}\n'
S1 = SKILL.format(name="s1", doc="First skill.", value=1)
S2A = SKILL.format(name="s2", doc="Second skill, version A.", value=2)
S2B = SKILL.format(name="s2", doc="Second skill, version B.", value=3)


def _trajectory(path: str, turns: list[tuple[dict[str, int], int, int]]) -> str:
    """`turns`: (skill calls, actions, levels completed after the cell)."""
    done = 0
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps({"type": "episode_start"}) + "\n")
        for turn, (calls, n, after) in enumerate(turns):
            actions = [{"action": "ACTION1", "levels_completed": after if i == n - 1 else done} for i in range(n)]
            handle.write(json.dumps({"type": "tool_call", "turn": turn, "code": "x", "skill_calls": calls,
                                     "actions": actions, "levels_completed": after}) + "\n")
            done = after
    return path


def fixture(root: str, cleared: bool = True) -> tuple[list[dict[str, Any]], dict[str, Harness]]:
    """vA (s1, s2 version A; accepted) and vB (s1, s2 version B; rejected), two
    episodes each. With `cleared`: vA seed 1 clears Levels 1 and 2 and reaches
    Level 3, seed 2 clears Level 1; vB clears nothing."""
    os.makedirs(root, exist_ok=True)
    one, two = (1, 2) if cleared else (0, 0)
    runs = {
        "vA": [[({"s1": 2}, 3, 0), ({"s1": 1, "s2": 1}, 2, one), ({"s2": 3}, 4, one), ({"s1": 1}, 1, two), ({}, 2, two)],
               [({"s1": 4}, 5, one), ({"s1": 1}, 2, one)]],
        "vB": [[({"s1": 1}, 10, 0)], [({"s2": 5}, 10, 0)]],
    }
    scores = {"vA": [0.5, 0.4], "vB": [0.4, 0.1]}
    versions, harnesses = [], {}
    for index, (version, s2) in enumerate((("vA", S2A), ("vB", S2B))):
        skills = {"s1": S1, "s2": s2}
        harnesses[version] = Harness(version, None, index, {"system": "s", "format": "```python"}, ["a", "b", "c"], skills)
        episodes = [{"seed": seed, "episode": seed, "win_levels": 7, "level1_score": scores[version][seed - 1],
                     "trajectory": _trajectory(os.path.join(root, f"{version}_{seed}_{cleared}.jsonl"), turns)}
                    for seed, turns in enumerate(runs[version], start=1)]
        versions.append({"version": version, "round": index, "episodes": episodes, "score_mean": 0.0, "gate_mean": 0.0,
                         "gate": {"decision": "accepted" if version == "vA" else "rejected"},
                         "skill_usage": {n: {"source_hash": source_hash(s)} for n, s in skills.items()}})
    return versions, harnesses


def split_checks(root: str) -> tuple[list[dict[str, Any]], dict[str, Harness]]:
    print("F3: skills in cleared vs failed levels, against hand counts (#25)")
    versions, harnesses = fixture(root)
    episodes = level_split.episodes_of(versions)
    s1, s2a, s2b = (level_split.skill_id(n, source_hash(s)) for n, s in (("s1", S1), ("s2", S2A), ("s2", S2B)))
    check([(e["cleared"], e["reached"]) for e in episodes] == [(2, 3), (1, 2), (0, 1), (0, 1)],
          "highest level per episode: 3, 2, 1, 1")
    row = level_split.skill_split(episodes, s1)
    one, two = row["1"]["groups"]
    check(row["1"]["split"] == "clear" and one == {"episodes": 2, "called_in": 2, "share": 1.0, "calls": 7,
                                                   "calls_per_episode": 3.5, "first_call_action_median": 1.0}
          and two == {"episodes": 2, "called_in": 1, "share": 0.5, "calls": 1, "calls_per_episode": 0.5,
                      "first_call_action_median": 1} and row["1"]["called_in_clearing_cell"] == 2,
          "s1 on Level 1: 7 calls in the 2 episodes that cleared it, 1 in the 2 that did not, in both clearing cells")
    one, two = row["2"]["groups"]
    check(one["calls"] == 1 and one["first_call_action_median"] == 5 and two["calls"] == 1
          and two["first_call_action_median"] == 1 and row["2"]["called_in_clearing_cell"] == 1,
          "s1 on Level 2: only the calls made there; its first action is counted on that level (5 and 1)")
    row = level_split.skill_split(episodes, s2a)
    check([g["episodes"] for g in row["1"]["groups"]] == [2, 0] and row["1"]["groups"][0]["called_in"] == 1
          and row["1"]["groups"][0]["first_call_action_median"] == 4 and row["2"]["called_in_clearing_cell"] == 0,
          "s2 version A: only the episodes that had this source; not called in Level 2's clearing cell")
    check(level_split.skill_split(episodes, s2b)["1"]["groups"][0]["episodes"] == 0,
          "s2 version B is another skill: its episodes cleared nothing")
    pair = level_split.pairs(episodes, [s1, s2a], 1, "clear")
    check(len(pair) == 1 and pair[0]["cells"] == [1, 0], "s1 + s2 in the same Level-1 cell: once, in a cleared episode")
    far = level_split.how_far(episodes)
    check([(r["level"], r["episodes"]) for r in far] == [(3, 1), (2, 1), (1, 2)]
          and {s["id"]: (s["called_in"], s["had_it"]) for s in far[2]["skills"]} == {s1: (1, 2), s2b: (1, 2)},
          "how far: the skills each group called")
    made = level_split.section(episodes, harnesses["vA"])
    text = made["text"]
    order = [text.index(f"LEVEL {k}:") for k in (3, 2, 1)]
    check(order == sorted(order) and "no clear yet" in text.split("LEVEL 2:")[0] and s2b in text
          and "LEVEL 1: reached by 4 episodes, cleared by 2." in text and len(text) <= level_split.MAX_CHARS,
          f"the section: later levels first, Level 3 without a clear, {len(text)} characters")
    short = level_split.section(episodes, harnesses["vA"], 1200)["text"]
    check(len(short) <= 1200 and "LEVEL 3:" in short and "left out" in short, "a cut takes Level 1's lines first")

    versions0, harnesses0 = fixture(root, cleared=False)
    episodes0 = level_split.episodes_of(versions0)
    row = level_split.skill_split(episodes0, s1)
    check(row["1"]["split"] == "score" and [g["episodes"] for g in row["1"]["groups"]] == [1, 3]
          and list(row) == ["1"], "no clear in the run: Level 1 split by its score between two different scores "
                                  "(0.5 | 0.4, 0.4, 0.1: the two 0.4 stay together), and no later level")
    text = level_split.section(episodes0, harnesses0["vA"])["text"]
    check("higher-scoring" in text and "cleared 2/2" not in text, "labelled higher-scoring / lower-scoring")
    for e in episodes0:
        e["level1_score"] = 0.3
    check(level_split.skill_split(episodes0, s1)["1"]["split"] == "none", "equal scores: no split")
    return versions, harnesses


# ---------------------------------------------------------------------------
# 5. F1
# ---------------------------------------------------------------------------


def archive_checks(root: str, versions: list[dict[str, Any]], harnesses: dict[str, Harness]) -> None:
    print("F1: the skill archive (#25)")
    entries = skill_archive.build(versions, lambda v: harnesses[v], tests={})
    by = {e["id"]: e for e in entries}
    s1, s2a, s2b = (level_split.skill_id(n, source_hash(s)) for n, s in (("s1", S1), ("s2", S2A), ("s2", S2B)))
    check([e["id"] for e in entries] == [s1, s2a, s2b], "one entry per distinct source, in order of appearance")
    check([v["version"] for v in by[s1]["versions"]] == ["vA", "vB"] and by[s1]["calls"] == 10
          and by[s1]["calls_per_level"] == {"1": 8, "2": 2} and by[s1]["episodes_called"] == 3
          and by[s1]["rank_score"] == 0.75, "s1: in both versions, 10 calls (8 on Level 1, 2 on Level 2), "
                                            "3 level clears in the episodes that called it / 4 episodes")
    check(by[s2a]["rank_score"] == 1.0 and by[s2b]["rank_score"] == 0.0 and by[s2b]["calls"] == 5
          and by[s2b]["versions"][0]["gate"] == "rejected", "s2 A: 2 / 2; s2 B, of a rejected version: 0 / 2")
    path = skill_archive.write(root, entries)
    first = open(path, "rb").read()
    skill_archive.write(root, skill_archive.build(versions, lambda v: harnesses[v], tests={}))
    check(open(path, "rb").read() == first and skill_archive.load(root) == entries,
          "building it again gives the same file, and it reads back")

    made = skill_archive.section(entries, harnesses["vA"])
    check(made["data"]["shown"] == [s2b] and "a different skill with this name" in made["text"]
          and "| def s2():" in made["text"], "the section leaves out the parent's skills and notes a taken name")
    big = []
    for i in range(12):
        source = f'def k{i}():\n    """Skill {i}."""\n' + "".join(f"    a{j} = {j}\n" for j in range(100)) + "    return 1\n"
        big.append(dict(by[s2a], id=f"k{i}@{i:08d}", name=f"k{i}", source=source, rank_score=float(12 - i)))
    made = skill_archive.section(big, harnesses["vA"])
    shown, sources = made["data"]["shown"], made["data"]["with_source"]
    check(len(shown) == 8 and shown[0] == "k0@00000000" and 0 < len(sources) < 8 and sources == shown[:len(sources)]
          and len(made["text"]) <= 6000 and all(i in made["text"] for i in shown),
          f"at most 8 skills in 6,000 characters: {len(sources)} with source, the lowest-ranked lose theirs first")
    check(skill_archive.section([], harnesses["vA"])["text"].endswith("None yet."), "an empty archive says so")

    got = normalise({"op": "add", "target": "skill", "from_archive": s2b, "rationale": "r"}, "meta", archive=by)
    check(got["name"] == "s2" and got["content"] == S2B and got["from_archive"] == s2b and "test" not in got,
          "an import gets the exact source under its name")
    for raw, archive, label in (
            ({"op": "add", "target": "skill", "from_archive": "s2@ffffffff"}, by, "an unknown id is refused"),
            ({"op": "edit", "target": "skill", "from_archive": s2b}, by, "only an add can restore a skill"),
            ({"op": "compose", "target": "skill", "name": "x", "parts": ["a", "b"], "content": "x"}, None,
             "without fix_f a compose edit is refused, as before")):
        try:
            normalise(raw, "meta", archive=archive, compose=False)
            check(False, label)
        except EditError as error:
            check(True, f"{label} ({error})")


# ---------------------------------------------------------------------------
# 6 and 7. F2 and edit sets
# ---------------------------------------------------------------------------


def _compose(name: str, body: str, parts: list[str], test: str | None = None, args: str = "") -> dict[str, Any]:
    source = f'def {name}({args}):\n    """Uses {" and ".join(parts)}."""\n' + "".join(
        f"    {line}\n" for line in body.splitlines())
    return {"op": "compose", "target": "skill", "name": name, "parts": parts, "content": source,
            "test": test or f"{name}()", "rationale": "test", "source": "meta"}


def _run(cfg: dict[str, Any], parent: Harness, episodes: list[dict[str, Any]], edits: list[dict[str, Any]],
         archive: dict[str, Any] | None = None, store: RejectedStore | None = None) -> dict[str, Any]:
    child, passed, dropped, info = validate(parent, edits, episodes, cfg, "vC", 9, log=lambda _m: None,
                                            rejected=store, skill_archive=archive or {},
                                            compose_checker=ComposeChecker(cfg, episodes))
    return {"child": child, "passed": {p["id"]: p for p in passed}, "dropped": {d["id"]: d for d in dropped},
            "info": info}


def compose_checks(root: str) -> None:
    print("F2: the compose edit and its check (#25)")
    cfg = small_cfg()
    parent = harness_with(cfg, PARTS)
    rows = [play(cfg, parent, CELLS, os.path.join(root, "compose"), seed) for seed in (1, 2)]
    episodes = load_episodes({"episodes": rows})
    acts, reads = ["go_a", "go_b"], ["count_seen", "first_seen"]

    done = _run(cfg, parent, episodes, [
        _compose("both_moves", "go_a()\nreturn go_b()", acts),
        _compose("half_move", "go_a()\nif False:\n    go_b()\nreturn 1", acts),
        _compose("seen_all", "return {'n': count_seen(), 'at': first_seen()}", reads),
        _compose("seen_none", "count_seen()\nfirst_seen()", reads),
        _compose("seen_fails", "count_seen()\nfirst_seen()\nraise ValueError('late')",
                 reads, test="try:\n    seen_fails()\nexcept ValueError:\n    pass"),
        _compose("one_part", "return count_seen()", ["count_seen"]),
        _compose("not_called", "return count_seen()", reads),
        _compose("no_such", "return count_seen(), nowhere()", ["count_seen", "nowhere"]),
        _compose("rebinds", "first_seen = count_seen\nreturn first_seen(), count_seen()", reads),
        _compose("resets", "go_a()\ngo_b()\nreturn action(0)", acts),
    ])
    passed, dropped = done["passed"], done["dropped"]
    check(set(passed) == {"r9-e1", "r9-e3"}, f"the two sound compose edits pass, the other 8 do not ({sorted(passed)})")
    states = passed["r9-e1"]["compose"]["states"]
    check(passed["r9-e1"]["compose"]["verdict"] == "ok" and not passed["r9-e1"]["compose"]["flags"]
          and [(s["seed"], s["turn"], s["level"]) for s in states] == [(1, 0, 1), (2, 0, 1), (1, 2, 1), (2, 2, 1)]
          and all(s["original_actions"] == 2 and s["cells"] >= s["original_cells"] > 0 for s in states),
          "acting: tested in the cells that called both parts, round-robin over the seeds, on the parts' 2 actions only "
          "(the cell's own third action is not theirs)")
    check(set(PARTS) <= set(done["child"].skills) and "both_moves" in done["child"].skills, "the parts stay")
    want = {"r9-e2": ("compose_weaker", "unchanged that the parts' own actions changed"),
            "r9-e4": ("compose_weaker", "returns nothing"), "r9-e5": ("compose_weaker", "it fails where the parts run"),
            "r9-e6": ("applies", "at least two"), "r9-e7": ("static tests", "does not call its part(s) first_seen"),
            "r9-e8": ("applies", "nowhere"), "r9-e9": ("static tests", "rebinds"),
            "r9-e10": ("compose_weaker", "a level reset that the original cell did not")}
    for edit_id, (stage, text) in want.items():
        item = dropped.get(edit_id) or {}
        check(item.get("stage") == stage and text in item.get("reason", ""),
              f"{item.get('what')}: {item.get('stage')}: {item.get('reason')}")
    count = done["info"]["compose"]
    check(count["checked"] == 6 and count["passed"] == 2 and count["dropped"] == 4 and count["env_steps"] > 0,
          f"counts: {count['checked']} checked, {count['dropped']} dropped, {count['env_steps']} env steps apart")

    # no cell called both parts: the start / middle / late states and a stand-in
    lone = [play(cfg, parent, ["go_a()", "action(2)", "print(count_seen())", "go_b()"], os.path.join(root, "lone"), 1)]
    lone = load_episodes({"episodes": lone})
    done = _run(cfg, parent, lone, [_compose("both_moves", "go_a()\nreturn go_b()", acts),
                                    _compose("half_move", "go_a()\nif False:\n    go_b()\nreturn 1", acts),
                                    _compose("seen_all", "return (count_seen(), first_seen())", reads)])
    check(set(done["passed"]) == {"r9-e1", "r9-e3"} and done["dropped"]["r9-e2"]["stage"] == "compose_weaker"
          and all(r["flags"] == ["no_shared_cell"] and len(r["states"]) == 3 for r in done["info"]["compose"]["results"]),
          "no cell called every part: checked in the start / middle / late states against each part run once, flagged")

    # the actions cannot be matched: the cell cannot be reproduced
    broken = copy.deepcopy(episodes)
    for episode in broken:
        turn = next(r for r in episode["records"] if r.get("type") == "tool_call" and r["turn"] == 0)
        turn["code"] = "go_a()\ngo_b()\naction(4)"  # not what was played
    done = _run(cfg, parent, broken, [_compose("both_moves", "go_a()\nreturn go_b()", acts),
                                      _compose("half_move", "go_a()\nif False:\n    go_b()\nreturn 1", acts)])
    results = {r["name"]: r for r in done["info"]["compose"]["results"]}
    check(all("actions_not_matched" in r["flags"] for r in results.values())
          and results["half_move"]["verdict"] == "weaker" and "the original cell changed" in results["half_move"]["summary"],
          "actions that cannot be matched: compared with the whole cell's number of changed cells, flagged")

    # a delete that leaves a part's name in the composed skill
    child = _run(cfg, parent, episodes, [_compose("both_moves", "go_a()\nreturn go_b()", acts)])["child"]
    done = _run(cfg, child, episodes, [{"op": "delete", "target": "skill", "name": "go_b", "source": "meta"}])
    item = done["dropped"].get("r9-e1") or {}
    check(item.get("stage") == "skill-name check" and "go_b" in item["reason"],
          f"deleting a part of a composed skill is dropped: {item.get('reason')}")


def set_checks(root: str) -> None:
    print("edit sets: archive imports and compose edits (#25)")
    cfg = small_cfg()
    parent = harness_with(cfg, {k: v for k, v in PARTS.items() if k != "go_b"})
    # episodes of a parent without go_b, so its replay reproduces them
    own = [play(cfg, parent, ["go_a()", "action(3)", "print(count_seen())\naction(2)"], os.path.join(root, "set"), 1)]
    own = load_episodes({"episodes": own})
    sid = level_split.skill_id("go_b", source_hash(PARTS["go_b"]))
    archive = {sid: {"id": sid, "name": "go_b", "source": PARTS["go_b"], "test": "go_b()"}}
    restore = {"op": "add", "target": "skill", "from_archive": sid, "rationale": "r", "source": "meta"}
    good = _compose("both_moves", "go_a()\nreturn go_b()", ["go_a", "go_b"])
    weak = _compose("half_move", "go_a()\nif False:\n    go_b()\nreturn 1", ["go_a", "go_b"])

    done = _run(cfg, parent, own, [restore], archive)
    check(done["child"].skills.get("go_b") == PARTS["go_b"] and done["passed"]["r9-e1"]["edit"]["test"] == "go_b()",
          "an import passes Validate like any other add, with the test it first passed with")
    done = _run(cfg, parent, own, [good, restore], archive)
    check(set(done["passed"]) == {"r9-e1", "r9-e2"}, "a compose edit listed before the import of its part waits for it")
    done = _run(cfg, parent, own, [good], archive)
    check((done["dropped"].get("r9-e1") or {}).get("stage") == "applies", "without the import it does not apply")
    done = _run(cfg, parent, own, [dict(good, op="add", name="fresh", parts=None, content=PARTS["go_b"].replace("go_b", "fresh"),
                                       test="fresh()"),
                                   _compose("uses_fresh", "go_a()\nreturn fresh()", ["go_a", "fresh"])], archive)
    check("added in the same edit set" in (done["dropped"].get("r9-e2") or {}).get("reason", ""),
          "a part must be the parent's or restored, not a plain add of the same set")
    other = harness_with(cfg, PARTS | {"go_b": GO.format(name="go_b", a=2)})
    theirs = load_episodes({"episodes": [play(cfg, other, ["go_a()"], os.path.join(root, "other"), 1)]})
    done = _run(cfg, other, theirs, [restore], archive)
    check("a different skill named 'go_b'" in done["dropped"]["r9-e1"]["reason"], "a taken name: the import does not apply")

    def store(folder: str) -> RejectedStore:
        out = RejectedStore(os.path.join(root, folder, "rejected_edits.jsonl"))
        add = {"op": "add", "target": "skill", "name": "go_b", "content": PARTS["go_b"], "test": "go_b()",
               "source": "meta", "id": "r3-e1"}
        out.add(make_entry("r3-e1", 3, "v3", add, parent, "gate: rejected"))
        return out

    done = _run(cfg, parent, own, [restore], archive, store("s1"))
    check(done["dropped"]["r9-e1"]["stage"] == "repeat", "an import alone of a rejected version's skill is a repeat")
    done = _run(cfg, parent, own, [restore, good], archive, store("s2"))
    check(set(done["passed"]) == {"r9-e1", "r9-e2"}
          and done["info"]["repeat"]["exempt"] == [{"id": "r9-e1", "kept": True}],
          "used by a compose edit of the same set it is let through")
    step = {"op": "edit", "target": "step", "index": 1, "content": "OBSERVE: read the screen first.", "source": "meta"}
    done = _run(cfg, parent, own, [restore, weak, step], archive, store("s3"))
    check(done["dropped"]["r9-e1"]["stage"] == "repeat" and done["dropped"]["r9-e2"]["stage"] == "compose_weaker"
          and set(done["passed"]) == {"r9-e3"} and "go_b" not in done["child"].skills
          and done["info"]["repeat"]["exempt"] == [{"id": "r9-e1", "kept": False}]
          and done["info"]["compose"]["checked"] == 1,
          "if that compose edit fails, the import is a repeat after all, the compose edit keeps its reason and the rest "
          "of the set still passes")


# ---------------------------------------------------------------------------
# 8. the Meta input and the measures
# ---------------------------------------------------------------------------


def _report(cfg: dict[str, Any]) -> tuple[dict[str, Any], Harness]:
    from scorer.tests23 import forced_clear, report_for

    root = tempfile.mkdtemp(prefix="t25m_")
    try:
        run = forced_clear("ft09", root, load("config_evolve_23.yaml", "ft09"))
        return report_for(run), build_v0(cfg["v0_drop_prompts"], cfg["v0_task"])
    finally:
        shutil.rmtree(root, ignore_errors=True)


def prompt_checks(versions: list[dict[str, Any]], harnesses: dict[str, Harness]) -> None:
    print("the Meta input (#25)")
    new, old = load(CONFIG, "ft09"), load("config_evolve_23.yaml", "ft09")
    report, v0 = _report(new)
    before = meta_messages(report, v0, old)
    entries = skill_archive.build(versions, lambda v: harnesses[v], tests={})
    report["fix_f"] = fix_f.sections_from(versions, entries, harnesses["vA"], new)
    system, user = (m["content"] for m in meta_messages(report, v0, new))
    added = [line for line in system.splitlines() if line not in before[0]["content"].splitlines()]
    check(added == (fix_f.FORMAT_ARCHIVE + fix_f.FORMAT_COMPOSE + fix_f.GUIDANCE_COMPOSE).splitlines()
          and "\n".join(line for line in system.splitlines() if line not in added)
          == "\n".join(before[0]["content"].splitlines()),
          "the system prompt gains the two edit-format lines and one guidance line, nothing else")
    from evolve.factcheck import edit_text

    check("go_a()" in edit_text(_compose("both_moves", "go_a()\nreturn go_b()", ["go_a", "go_b"])),
          "the fact-check reads a composed skill's code")
    json.loads(fix_f.FORMAT_COMPOSE.replace("R}", '"r"}').replace(":N", ':"n"').replace("[A,B]", '["a","b"]')
               .replace("SOURCE", '"s"').replace("CODE", '"c"'))
    texts = fix_f.section_texts(report)
    check(user.replace("".join(f"{t}\n\n" for t in texts), "") == before[1]["content"] and len(texts) == 2
          and user.index("FRAME EVIDENCE") < user.index("SKILLS IN CLEARED VS FAILED LEVELS")
          < user.index("SKILL ARCHIVE") < user.index("Propose your edits now"),
          "the user message gains the two sections, after the frame evidence, nothing else")


def measures_checks(root: str) -> None:
    print("measures (#25)")
    good = _compose("both_moves", "go_a()\nreturn go_b()", ["go_a", "go_b"])
    restore = {"op": "add", "target": "skill", "from_archive": "go_b@00000000", "source": "meta"}
    step = {"op": "edit", "target": "step", "index": 1, "content": "x", "source": "meta"}
    attempts = [{"attempt": 1, "rules": [], "meta": {"edits": [good, restore, step]},
                 "dropped": [{"id": "e2", "stage": "repeat", "edit": restore}],
                 "passed": [{"id": "e1", "edit": good}, {"id": "e3", "edit": step}],
                 "info": {"compose": {"checked": 1, "passed": 1, "dropped": 0, "unverifiable": 0,
                                      "results": [{"flags": ["no_shared_cell"]}]}}}]
    row = fix_f.round_measures(attempts, {"fix_f": {"skill_archive": {"text": "abc"}, "level_split": {"text": "ab"}}})
    check(row["edits_proposed_by_type"] == {"compose": 1, "archive import": 1, "edit step": 1}
          and row["edits_dropped_by_type"] == {"archive import": 1}
          and row["edits_passed_by_type"] == {"compose": 1, "edit step": 1}
          and row["compose_flags"] == {"no_shared_cell": 1} and row["section_chars"] == {"skill_archive": 3, "level_split": 2},
          "edits by type, compose flags and section sizes per round")

    cfg = small_cfg()
    harness = harness_with(cfg, PARTS | {"both_moves": good["content"]})
    folder = os.path.join(root, "measures")
    row = play(cfg, harness, ["both_moves()\ngo_a()", "go_b()"], folder, 1)
    os.makedirs(os.path.join(folder, "reports", "round_1"), exist_ok=True)
    with open(os.path.join(folder, "reports", "round_1", "validation.json"), "w", encoding="utf-8") as handle:
        json.dump({"attempts": attempts}, handle)
    archive = {"rounds": [{"round": 1}], "versions": [
        {"version": "v1", "round": 1, "episodes": [row],
         "skill_usage": {n: {"source_hash": source_hash(s)} for n, s in harness.skills.items()}}]}
    fix_f.record_measures(archive, folder)
    made = archive["versions"][0]["composed"]["both_moves"]
    check(made["levels"] == {"1": {"composed_calls": 1, "parts_direct": {"go_a": 1, "go_b": 1},
                                   "parts_nested": {"go_a": 1, "go_b": 1}}},
          "per composed skill and level: the player's calls to it, and to its parts directly and through it")


class FixFMeta:
    """Round 1: a compose edit. Later rounds: what the archive section offers
    is restored and used in a new compose edit; if it offers nothing, a step
    edit. Keeps the inputs it was sent."""

    model = "stub-meta"

    def __init__(self) -> None:
        self.seen: list[str] = []

    def complete(self, messages: list[dict[str, str]], max_tokens: int | None = None) -> Any:
        import re

        from harness.model import ModelResponse

        user = messages[-1]["content"]
        self.seen.append(user)
        offered = re.search(r"^\d+\. (screen_facts@[0-9a-f]{8}): ", user, re.MULTILINE)
        n = len(self.seen)
        if n == 1:
            edits = [_compose("screen_facts", "return {'n': len(player_detector() or []), 'map': obstacle_map()}",
                              ["player_detector", "obstacle_map"])]
        elif offered:
            edits = [{"op": "add", "target": "skill", "from_archive": offered.group(1), "rationale": "test"},
                     _compose("more_facts", "return {'facts': screen_facts(), 'corner': grid_region(0, 0, 1, 1)}",
                              ["screen_facts", "grid_region"])]
        else:
            edits = [{"op": "edit", "target": "step", "index": 1, "content": f"OBSERVE: look first, version {n}.",
                      "rationale": "test"}]
        for edit in edits:
            edit.pop("source", None)
        text = json.dumps({"analysis": "test", "edits": edits})
        return ModelResponse(text=text, tokens_in=100, tokens_out=50, latency_ms=1)


def loop_checks(root: str) -> None:
    print("three rounds of the real loop with Fix F (#25)")
    from evolve import loop
    from evolve.stub import StubPlayer

    cfg = load(CONFIG, "ls20")
    cfg["budget"] |= {"max_actions": 12, "wall_clock_s": 300}
    cfg["seeds"], cfg["parallel_episodes"], cfg["snapshots"] = [1, 2], 2, [1, 3]
    cfg["factcheck"]["enabled"] = False
    cfg["gate"]["epsilon"] = 0.0  # equal progress: no efficiency win, so every child here is rejected
    folder, meta, logged = os.path.join(root, "loop"), FixFMeta(), []
    paths = loop.Paths(folder, title="tests25")
    archive = loop.run(cfg, paths, 3, lambda seed: StubPlayer(seed=seed), lambda: meta, log=logged.append)
    rounds = {r["round"]: r for r in archive["rounds"]}
    entries = {e["name"]: e for e in skill_archive.load(folder)}
    check([rounds[i]["child"] for i in (1, 2, 3)][0] == "v1" and "screen_facts" in entries,
          f"round 1's composed skill was played and is in the archive ({[r['decision'] for r in archive['rounds']]})")
    gates = {v["version"]: v["gate"]["decision"] for v in archive["versions"]}
    check(all(x["gate"] == gates[x["version"]] for e in entries.values() for x in e["versions"]),
          "the archive file has each version's gate result, the last one included")
    check(all("SKILLS IN CLEARED VS FAILED LEVELS" in u and "SKILL ARCHIVE" in u for u in meta.seen),
          "every round's Meta input has both sections")
    kinds = rounds[1]["measures"]["fix_f"]
    check(kinds["edits_passed_by_type"].get("compose") == 1 and kinds["compose_check"]["passed"] == 1
          and kinds["section_chars"]["skill_archive"] > 0, "round 1's measures: one compose edit passed its check")
    composed = {v["version"]: sorted(v.get("composed") or {}) for v in archive["versions"]}
    check(composed["v1"] == ["screen_facts"] and composed["v0"] == [], f"composed skills per version: {composed}")
    if gates["v1"] == "rejected":
        two = rounds[2]["measures"]["fix_f"]
        check(two["edits_passed_by_type"] == {"archive import": 1, "compose": 1}
              and composed["v2"] == ["more_facts", "screen_facts"],
              "round 2: the rejected version's composed skill was restored and built on, past the repeat check")
        check("from the archive (screen_facts@" in open(os.path.join(folder, "CHANGELOG.md"), encoding="utf-8").read(),
              "the changelog names the import and its id")
    changelog = open(os.path.join(folder, "CHANGELOG.md"), encoding="utf-8").read()
    check("compose check: not weaker than its parts" in changelog, "the changelog has the compose check's result")
    files = [os.path.join(folder, n) for n in ("skill_archive.jsonl", "CHANGELOG.md")]
    before = [open(p, "rb").read() for p in files]
    n = len(meta.seen)
    loop.run(cfg, paths, 3, lambda seed: StubPlayer(seed=seed), lambda: meta, log=lambda _m: None)
    check([open(p, "rb").read() for p in files] == before and len(meta.seen) == n,
          "running it again plays nothing, asks nothing and changes neither file")


def leak_checks() -> None:
    print("leak test: the #25 texts (#25)")
    texts = {"edit format": fix_f.FORMAT_ARCHIVE + fix_f.FORMAT_COMPOSE, "guidance": fix_f.GUIDANCE_COMPOSE,
             "module texts": " ".join(str(d) for d in (compose.__doc__, level_split.__doc__, skill_archive.__doc__))}
    empty = Harness("v", None, 0, {}, [], {})
    texts["empty sections"] = skill_archive.section([], empty)["text"] + level_split.section([], empty)["text"]
    for game in GAMES:
        found = {name: leaks(game, text) for name, text in texts.items() if leaks(game, text)}
        check(not found, f"{game}: none {found or ''}")


def _split_and_archive(root: str) -> None:
    versions, harnesses = split_checks(os.path.join(root, "fixture"))
    archive_checks(root, versions, harnesses)
    prompt_checks(versions, harnesses)


# Independent of each other: `python -m scorer.tests25 compose sets` runs some,
# so they can run side by side.
PARTS_OF_SUITE = {
    "config": lambda root: (config_checks(), guard_checks(), leak_checks()),
    "nested": lambda root: (nested_checks(root), measures_checks(root)),
    "split": _split_and_archive,
    "compose": compose_checks,
    "sets": set_checks,
    "loop": loop_checks,
}


def main(parts: list[str] | None = None) -> None:
    for name in parts or list(PARTS_OF_SUITE):
        root = tempfile.mkdtemp(prefix="t25_")
        try:
            PARTS_OF_SUITE[name](root)
        finally:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    import sys

    main(sys.argv[1:])
    print(f"#25 self-tests passed: {', '.join(sys.argv[1:]) or 'all'}")
