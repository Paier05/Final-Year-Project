"""Self-tests for issue #27 (Fix G): `python -m scorer.tests27` (also run by
`python -m evolve.selftest`). No model calls; the games run offline.

1. config: #25's plus `fix_g`, 5 rounds, the model it in fact ran on; the job
   scripts; without `fix_g` the Meta prompt, the player's system prompt and an
   episode's turn messages are as before.
2. G1: what counts as the same line, which lines are protected and since when,
   the append edit, `protected_text` drops through Validate, a corrected
   resend is no repeat, protected text out of the fact-check.
3. G2: the block on hand-built frames against hand counts (block and click
   games), its caps, a level change starts it afresh; an ls20 episode that
   steps on the switch: the block in the turn message and the trajectory.
4. G3: fixed positions from the source, the other-level check on ft09's Level
   1 and 2, the section, the Level-1 check through Validate.
5. the measures, and two rounds of the real loop from a start harness.
6. leak test: the new texts and sections for all three games.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from typing import Any

import numpy as np

os.environ.setdefault("OPERATION_MODE", "offline")

from evolve import fix_f, fix_g, general_skills, key_changes, protected  # noqa: E402
from evolve.action_loop import read_records  # noqa: E402
from evolve.analyze import load_episodes  # noqa: E402
from evolve.edits import EditError, normalise  # noqa: E402
from evolve.general_skills import Level1Checker, fixed_positions  # noqa: E402
from evolve.harness import Harness, load_harness  # noqa: E402
from evolve.propose import meta_messages  # noqa: E402
from evolve.rejected import RejectedStore, make_entry  # noqa: E402
from evolve.seed_v0 import TASK_ALL_LEVELS, build_v0  # noqa: E402
from evolve.validate import validate  # noqa: E402
from scorer.tests import WIN, leaks  # noqa: E402
from scorer.tests25 import check, load, play  # noqa: E402

GAMES = ("ls20", "ft09", "vc33")
CONFIG = "config_evolve_27.yaml"


def cfg_for(game: str, **budget: Any) -> dict[str, Any]:
    cfg = load(CONFIG, game)
    cfg["budget"] |= {"max_actions": 60, "wall_clock_s": 600} | budget
    cfg["factcheck"]["enabled"] = False
    return cfg


def seed_harness(cfg: dict[str, Any], prompts: dict[str, str] | None = None, skills: dict[str, str] | None = None,
                 version: str = "vP", parent: str | None = None) -> Harness:
    base = build_v0(cfg["v0_drop_prompts"], cfg["v0_task"])
    return Harness(version, parent, 0, dict(base.prompts) | (prompts or {}), list(base.steps),
                   dict(base.skills) | (skills or {}))


# ---------------------------------------------------------------------------
# 1. config
# ---------------------------------------------------------------------------


def config_checks(root: str) -> None:
    print("config: #25's as it ran, plus Fix G (#27)")
    new, old = load(CONFIG), load("config_evolve_25.yaml")
    changed = {k for k in old if new.get(k) != old[k]}
    check(changed == {"experiment", "rounds", "player", "meta", "snapshots", "final_check"} - (
        set() if new.get("experiment") != old.get("experiment") else {"experiment"}) and set(new) - set(old) == {"fix_g"},
        f"only the rounds, snapshots, final check, model names and fix_g differ ({sorted(changed)})")
    for role in ("player", "meta"):
        rest = lambda c: {k: v for k, v in c[role].items() if k not in ("model", "fallback_model")}  # noqa: E731
        check(rest(new) == rest(old) and new[role]["model"] == old[role]["fallback_model"],
              f"{role}: the 27B #25 ran on, every other setting as in #25")
    check(new["rounds"] == 5 and new["snapshots"] == [5] and new["seeds"] == [1, 2, 3, 4, 5]
          and new["final_check"]["seeds"] == [6, 7, 8, 9, 10] and new["final_check"]["labels"] == ["v0", "best@r5"],
          "5 rounds, seeds 1-5; final check of v0 and best@r5 on seeds 6-10")
    check(all(fix_g.flags(new).values()) and not any(fix_g.flags(old).values()) and new["fix_f"] == old["fix_f"]
          and all(fix_f.flags(new).values()), "Fix G on, Fix F still on; Fix G off in #25's config")
    job = open("cluster/job_v11.sh", encoding="utf-8").read()
    smoke = open("cluster/job_smoke_v11.sh", encoding="utf-8").read()
    check(all(x in job for x in (CONFIG, "--rounds 5", "-v11", "final_check", "EVO_ROUND0_OK=1", "ls20:ft09:vc33",
                                 "baselines/issue27_start_", "--start-harness"))
          and "v10" not in re.sub(r"#.*", "", job) and CONFIG in smoke and "evolve.selftest" in smoke,
          "the job scripts run this config in the -v11 folders, ft09 and vc33 from their start harnesses")
    for game in ("ft09", "vc33"):
        start = load_harness(f"issue27_start_{game}", "baselines")
        check(TASK_ALL_LEVELS in "\n".join(start.prompts.values()) and len(start.skills) >= 4,
              f"{game}'s start harness loads and has this run's task sentence")

    old_cfg, new_cfg = load("config_evolve_25.yaml", "ls20"), load(CONFIG, "ls20")
    from scorer.tests25 import _report

    report, v0 = _report(load("config_evolve_25.yaml", "ft09"))
    before = meta_messages(report, v0, load("config_evolve_25.yaml", "ft09"))
    report["fix_g"] = {"protected": protected.section([], new_cfg), "general": {"names": [], "text": ""}}
    after = meta_messages(report, v0, load(CONFIG, "ft09"))
    was, now = before[0]["content"].splitlines(), after[0]["content"].splitlines()
    added = "\n".join(line for line in now if line not in was)
    wanted = protected.FORMAT_APPEND + protected.VALIDATE_TEXT.format(min_clears=3) + general_skills.VALIDATE_TEXT
    check(all(line in added for line in wanted.splitlines()) and "KEY CHANGES ON" in added
          and len(added) < len(wanted) + len(key_changes.player_text(new_cfg)) + 200 and "begin its reply" in added,
          "the Meta system prompt gains the append edit, two checks and the player's new block, nothing else")
    check(after[1]["content"].replace(report["fix_g"]["protected"]["text"] + "\n\n", "") == before[1]["content"],
          "the Meta user message gains the sections only")
    plain, lined = v0.render_system(6, True), v0.render_system(6, True, key_changes.STEP_LINE)
    check(lined.replace("\n" + key_changes.STEP_LINE, "") == plain and lined.count(key_changes.STEP_LINE) == 1
          and key_changes.settings(old_cfg) is None, "the player's system prompt gains one line")
    cells = ["action(1)", "action(2)", "print(1)"]
    texts = {}
    for name, cfg in (("old", old_cfg), ("new", new_cfg)):
        cfg["budget"] |= {"max_actions": 10, "wall_clock_s": 300}
        row = play(cfg, build_v0(cfg["v0_drop_prompts"], cfg["v0_task"]), cells, os.path.join(root, name), 1)
        texts[name] = [r for r in read_records(row["trajectory"]) if r.get("type") == "tool_call"]
    check(all("key_changes" not in r for r in texts["old"]) and all("key_changes" in r for r in texts["new"])
          and [r["actions"][0]["effect"] for r in texts["old"][:2]] == [r["actions"][0]["effect"] for r in texts["new"][:2]],
          "without fix_g no block is made; play is the same")


# ---------------------------------------------------------------------------
# 2. G1
# ---------------------------------------------------------------------------

PLAN = "PLAN FOR EVERY LEVEL\n1. Try each control once.\n2. Write down what it moved.\n- Keep a list of tried cells."


def _entry(version: str, parent: str | None, clears: list[list[int]]) -> dict[str, Any]:
    return {"version": version, "parent": parent, "episodes": [
        {"seed": i + 1, "solved": bool(c), "level_clears": [{"level": n, "step": 9} for n in c]} for i, c in enumerate(clears)]}


def protect_checks(root: str) -> None:
    print("protected text (#27, G1)")
    cfg = cfg_for("ls20")
    key = protected.key
    check(key("2. Write  down x") == key("- Write down x") == (None, "Write down x") and key("On Level 2: - Go") == (2, "Go")
          and key("Go") != key("go"), "spacing and list markers do not make a line another line; the level mark is read")

    start = seed_harness(cfg, version="v0")
    a = seed_harness(cfg, {"strategy": PLAN}, version="v1", parent="v0")
    b = seed_harness(cfg, {"strategy": PLAN + "\nNew in v2."}, version="v2", parent="v1")
    c = seed_harness(cfg, {"strategy": PLAN + "\nNew in v3."}, version="v3", parent="v1")
    harnesses = {h.version: h for h in (start, a, b, c)}
    versions = [_entry("v0", None, [[1], [1], [1], [], []]), _entry("v1", "v0", [[1, 2], [1], [1], [], []]),
                _entry("v2", "v1", [[1], [1], [], [], []]), _entry("v3", "v1", [[1], [1], [1], [1], []])]
    found = {p: [x["line"] for x in protected.protected_lines(versions, p, harnesses.get, cfg)] for p in harnesses}
    check(found["v0"] == [] and found["v1"] == PLAN.splitlines(),
          "the seed harness's own lines are never protected; v1's four are (3 clears of Level 1)")
    check(found["v2"] == PLAN.splitlines(), "v2 cleared in 2 episodes only: its new line is not protected, v1's still are")
    check(found["v3"] == PLAN.splitlines() + ["New in v3."], "v3 cleared in 4: its new line is protected too")
    items = protected.protected_lines(versions, "v1", harnesses.get, cfg)
    check(items[0]["clears"] == {1: 3} and items[0]["by"] == "v1", "with the version and the clears that protect it")
    text = protected.section(items, cfg)["text"]
    check("4 prompt lines" in text and "Level 1 in 3 of 5 episodes" in text and "| 1. Try each control once." in text,
          "the section lists the lines and the clears")

    def prompt(content: str, op: str = "edit", name: str = "strategy") -> dict[str, Any]:
        return {"op": op, "target": "prompt", "name": name, "content": content, "rationale": "t", "source": "meta"}

    replaced = "Think about the goal first, then act on it with short tests of one thing at a time."
    edits = [prompt("Also: look at the edges.", "append"),
             prompt(replaced),
             prompt(PLAN.replace("1. Try", "On Level 1: 1. Try").replace("2. Write", "0. Look first.\n3. Write") + "\nOne more."),
             prompt(PLAN.replace("Try each control once", "Try each control twice")),
             {"op": "delete", "target": "prompt", "name": "strategy", "rationale": "t", "source": "meta"}]
    row = play(cfg, a, ["action(1)", "print(1)"], os.path.join(root, "p"), 1)
    episodes = load_episodes({"episodes": [row]})
    results = {}
    for i, edit in enumerate(edits):
        child, passed, dropped, info = validate(a, [edit], episodes, cfg, "vX", 1, log=lambda _m: None, protected=items)
        results[i] = (dropped[0]["stage"] if dropped else "passed", child.prompts.get("strategy") if child else None, info)
    check(results[0][0] == "passed" and results[0][1] == PLAN + "\nAlso: look at the edges.",
          "append adds its lines under the prompt's text")
    listed = normalise(dict(edits[0], content=["one", "two"]), "meta", append=True)
    check(listed["content"] == "one\ntwo", "LINES sent as a JSON list become lines, not the text of a Python list")
    check(results[2][0] == "passed", "lines added, renumbered and marked \"On Level 1:\" pass")
    check([results[i][0] for i in (1, 3, 4)] == [protected.STAGE] * 3 and results[1][2]["protected"]["dropped"] == ["r1-e1"],
          "replacing, rewording and deleting protected lines are dropped as protected_text")
    for bad, kwargs in ((edits[0], {}), (dict(edits[0], target="skill", name="x"), {"append": True})):
        try:
            normalise(bad, "meta", **kwargs)
            check(False, "append refused")
        except EditError:
            pass
    check(True, "append is refused without Fix G and for anything but a prompt")

    store = RejectedStore(os.path.join(root, "rejected.jsonl"))
    keep = [x["line"] for x in items]
    resent = normalise(prompt(PLAN + "\n" + replaced), "meta")
    store.add(make_entry("r1-a1-e1", 1, "v2", normalise(edits[1], "meta"), a, f"validate: {protected.STAGE}"))
    check(store.match(resent, a, 0.9, keep) is None, "the same text sent again with the protected lines is not a repeat")
    store.add(make_entry("v2-e1", 2, "v2", resent, a, "gate"))
    check(store.match(normalise(prompt(replaced, "append"), "meta", append=True), a, 0.9, keep) is not None,
          "but text rejected at the gate is, also as an append")
    other = normalise(prompt(PLAN + "\nCount the colours before the first action."), "meta")
    check(store.match(other, a, 0.9, keep) is None, "two edits that share only the protected lines are not repeats")
    check(protected.new_text(resent, items) == replaced, "the fact-check reads the new text only")


# ---------------------------------------------------------------------------
# 3. G2
# ---------------------------------------------------------------------------


def _step(step: int, action: str, before: np.ndarray, after: np.ndarray, click: tuple[int, int] | None = None) -> dict[str, Any]:
    return {"seed": 0, "step": step, "turn": 0, "action": action, "click": click, "before": before, "after": after}


def _block_screen(col: int, mark: int) -> np.ndarray:
    screen = np.zeros((64, 64), dtype=int)
    screen[30:34, col:col + 4] = 9
    screen[50:52, 50:52] = mark
    return screen


def block_checks(root: str) -> None:
    print("KEY CHANGES ON THIS LEVEL (#27, G2)")
    # a block walks right and left over cols 8..28; entering col 20 changes the mark
    cols = [8, 12, 16, 20, 24, 28, 24, 20, 16, 12, 8, 12, 16, 20, 24]
    rows, mark = [], 1
    for i in range(1, len(cols)):
        before, was = cols[i - 1], mark
        if cols[i] == 20:
            mark += 1
        rows.append(_step(i, "ACTION4" if cols[i] > before else "ACTION3", _block_screen(before, was), _block_screen(cols[i], mark)))
    items = key_changes.measure(rows)
    check(len(items) == 1 and items[0]["rows"] == [50, 51] and items[0]["cols"] == [50, 51] and items[0]["steps"] == [3, 7, 13]
          and items[0]["links"] == [{"cell": [30, 20], "times": 3, "followed": 3}],
          "one region away from the block, on steps 3, 7 and 13, each time the block entered (30, 20)")
    text = key_changes.render(items)
    check("rows 50–51, cols 50–51: changed on 3 steps (3, 7, 13). The block entered (30, 20) on 3 steps, and this region "
          "changed on 3 of them. Latest: 33/33 -> 44/44." in text, "the line says where, when, what it followed and the values")
    check(key_changes.measure(rows[:2]) == [] and key_changes.render([]) == key_changes.NONE, "nothing yet: \"none so far\"")
    check(key_changes.measure(rows, [(50, 50, 51, 51)]) == [], "a region the action record calls every-step is left out")

    screen, clicks = np.zeros((64, 64), dtype=int), []
    for i in range(1, 11):
        after = screen.copy()
        at = (10, 10) if i in (4, 8) else (20, 20 + i)
        after[at] = after[at] + 1
        if at == (10, 10):
            after[40:42, 40:44] += 1
        clicks.append(_step(i, "ACTION6", screen, after, at))
        screen = after
    items = key_changes.measure(clicks)
    check([(i["rows"], i["cols"], i["steps"]) for i in items] == [([40, 41], [40, 43], [4, 8])]
          and "You clicked (10, 10) on 2 steps, and this region changed on 2 of them." in key_changes.render(items),
          "clicks: the clicked cell itself is not listed, the region away from it is")

    many = [dict(items[0], rows=[r, r + 1], steps=list(range(1, 9))) for r in range(0, 60, 3)]
    text = key_changes.render(many)
    check(len(text) <= 1500 and text.count("\n- ") <= 8 and f"({len(many) - text.count(chr(10) + '- ')} more regions)" in text,
          f"20 regions: at most 8 lines and 1,500 characters ({text.count(chr(10) + '- ')} lines, {len(text)} characters)")

    from evolve.goal_score import level1_maze

    maze = level1_maze("ls20-9607627b")
    switch = (19, 30)
    back = maze.distances(switch)
    at, moves = tuple(maze.start), []
    size = min(abs(a[0] - at[0]) + abs(a[1] - at[1]) for a in back if a != at)
    names = {(0, -size): 1, (0, size): 2, (-size, 0): 3, (size, 0): 4}
    while at != switch:
        at, code = next(((at[0] + dx, at[1] + dy), n) for (dx, dy), n in names.items()
                        if back.get((at[0] + dx, at[1] + dy), 10**6) == back[at] - 1)
        moves.append(code)
    turn_back = {1: 2, 2: 1, 3: 4, 4: 3}[moves[-1]]
    moves += [turn_back, moves[-1], turn_back]
    cfg = cfg_for("ls20")
    row = play(cfg, build_v0(cfg["v0_drop_prompts"], cfg["v0_task"]),
               [f"action({m})" for m in moves] + ["notes = 'the region at rows 55-60 may matter'\nprint(1)"], os.path.join(root, "ls20"), 1)
    turns = [r for r in read_records(row["trajectory"]) if r.get("type") == "tool_call"]
    texts = [r["key_changes"]["text"] for r in turns if "text" in r["key_changes"]]
    check(texts[0] == key_changes.NONE and "The block entered (30, 19) on 2 steps, and this region changed on 2 of them." in texts[-1],
          "ls20 on the real game: after the second touch the block links the far change to the cell that caused it")
    asked = [r["key_changes"].get("asked", False) for r in turns]
    check(asked == [bool(r["key_changes"]["regions"]) for r in turns] and any(asked) and not all(asked),
          "the player is asked for its line on the turns where the block lists something, and only there")
    check(key_changes.answered("**KEY CHANGES:** it may turn\n...") and key_changes.answered("\nKEY CHANGES: x")
          and not key_changes.answered("Let me look.\nKEY CHANGES: x"), "an answer is a reply that begins with the line")
    used = fix_g.player_measures(read_records(row["trajectory"]))
    check(used["turns"] == len(turns) and used["turns_listed"] >= 2 and used["turns_notes_use"] >= 1 and used["errors"] == 0,
          f"per episode: {used}")

    cfg = cfg_for("ft09")
    win = "\n".join(f"action(6, x={x}, y={y})" for _a, x, y in WIN["ft09"])
    from evolve.action_loop import run_episode
    from evolve.replay import make_env
    from scorer.tests23 import CellPlayer

    cfg["budget"]["max_turns"] = 3
    player = CellPlayer([win, "action(6, x=5, y=5)", "print(1)"])
    run_episode(env=make_env(cfg["game"], seed=1), client=player, harness=build_v0(cfg["v0_drop_prompts"], cfg["v0_task"]),
                round_index=0, episode=1, seed=1, cfg=cfg, traj_root=os.path.join(root, "t"),
                frame_root=os.path.join(root, "f"), log=lambda _m: None)
    check(all(key_changes.TITLE in seen for seen in player.seen) and key_changes.NONE in player.seen[1],
          "every turn message has the block; a cleared level starts it afresh")
    check(not any(key_changes.ASK_LINE in seen for seen in player.seen), "nothing listed: nothing is asked")
    from evolve.action_loop import EpisodeAPI, user_message

    api = EpisodeAPI(make_env(cfg["game"], seed=1), 6, 10, 10, action_record=True)
    plain, more = (user_message(api, 0, None, None, "", 40, 10, None, None, "KEY", ask) for ask in (False, True))
    check(more.replace(key_changes.ASK_LINE + "\n\n", "") == plain and more.count(key_changes.ASK_LINE) == 1
          and more.rstrip().endswith("code block."), "the request is one line before the message's last line, nothing else changes")


# ---------------------------------------------------------------------------
# 4. G3
# ---------------------------------------------------------------------------

READER = '''def tile_state():
    """Colours of the tiles at fixed places."""
    g = grid()
    return [int(g[r, c]) for r in (38, 46, 54) for c in [38, 46, 54]]
'''
GENERAL = '''def tile_state(places=None):
    """Colours of the tiles at the given places, or at the usual ones."""
    g = grid()
    if places is None:
        places = [(r, c) for r in (38, 46, 54) for c in [38, 46, 54]]
    return [int(g[r, c]) for r, c in places]
'''
CLICKER = '''def press_all():
    """Click three places."""
    top = 37
    for i in range(3):
        action(6, x=top, y=top + 8 * i)
'''


def fixed_checks() -> None:
    print("fixed positions, from the source (#27, G3)")
    skills = {
        "tile_state": READER, "press_all": CLICKER, "by_args": 'def by_args(r, c):\n    """x"""\n    return grid()[r + 1, c]\n',
        "found": 'def found():\n    """x"""\n    g = grid()\n    return [g[r][c] for r, c in np.argwhere(g == 4)]\n',
        "edges": 'def edges():\n    """x"""\n    g = grid()\n    return g[0, -1]\n',
        "table": 'def table(colours):\n    """x"""\n    return colours[3]\n',
        "calls": 'def calls():\n    """x"""\n    return by_args(12, 40)\n',
        "block": 'def block():\n    """x"""\n    g = np.array(grid())\n    return g[10:20, 5]\n',
    }
    got = {n: fixed_positions(n, skills) for n in skills}
    check(got["tile_state"] == {"reads": {"rows": [38, 46, 54], "cols": [38, 46, 54]}}
          and got["press_all"] == {"clicks": {"rows": [37, 45, 53], "cols": [37]}}, "reads and clicks through names, loops and sums")
    check(got["calls"] == {"reads": {"rows": [12], "cols": [40]}} and got["block"] == {"reads": {"rows": [10, 19], "cols": [5]}},
          "constants handed to another skill's row and column arguments; slices")
    check(got["by_args"] == got["found"] == got["edges"] == got["table"] == {},
          "arguments, places found on the screen, the screen's edges and other lists are not fixed positions")


def _g3_run(root: str) -> tuple[dict[str, Any], Harness, list[dict[str, Any]]]:
    cfg = cfg_for("ft09")
    harness = seed_harness(cfg, skills={"tile_state": READER, "press_all": CLICKER})
    win = "\n".join(f"action(6, x={x}, y={y})" for _a, x, y in WIN["ft09"])
    cells = ["print(tile_state())", "print(tile_state())\n" + win, "print(tile_state())", "press_all()", "print(tile_state())"]
    return cfg, harness, load_episodes({"episodes": [play(cfg, harness, cells, os.path.join(root, "g3"), 1)]})


def general_checks(root: str) -> None:
    fixed_checks()
    print("the other-level check and the Level-1 check (#27, G3)")
    cfg, harness, episodes = _g3_run(root)
    check(general_skills.turn_levels(episodes[0]["records"]) == [1, 1, 2, 2, 2], "the level each turn started on")
    recorded = general_skills.recorded_calls(harness, episodes, cfg)
    check(recorded["tile_state"] == {1: [""], 2: [""]} and recorded["press_all"] == {2: [""]}, "the player's calls, per level")
    made = general_skills.survey(harness, episodes, cfg)
    rows = made["skills"]["tile_state"]["levels"]
    check(made["levels"] == [1, 2] and rows["1"]["results"].get("works") == 2 and sum(rows["2"]["results"].values()) == 3,
          f"every skill ran from saved states of both levels: { {l: r['results'] for l, r in rows.items()} }")
    fake = {"levels": [1, 2], "skills": {
        "tile_state": {"fixed": fixed_positions("tile_state", harness.skills), "levels": {
            "1": {"results": {"works": 5}}, "2": {"results": {general_skills.FLAT: 5}}}},
        "always_flat": {"fixed": {"reads": {"rows": [3]}}, "levels": {
            "1": {"results": {general_skills.FLAT: 5}}, "2": {"results": {general_skills.FLAT: 5}}}},
        "no_fixed": {"fixed": {}, "levels": {"1": {"results": {"works": 5}}, "2": {"results": {"error": 5}}}},
        "still_works": {"fixed": {"reads": {"rows": [3]}}, "levels": {"1": {"results": {"works": 5}},
                                                                    "2": {"results": {"error": 4, "works": 1}}}}}}
    part = general_skills.section(fake)
    check(part["names"] == ["tile_state"] and "worked from 0 of 5 states (returns one value over and over x5)" in part["text"]
          and "REQUIRED" in part["text"], "named: fixed positions and no use on a later level; not the other three")
    check(general_skills.section({"levels": [1], "skills": {}})["text"] == "", "no later level: no section")

    def edit(source: str) -> dict[str, Any]:
        return {"op": "edit", "target": "skill", "name": "tile_state", "content": source, "test": "assert tile_state()",
                "rationale": "t", "source": "meta"}

    broken = GENERAL.replace("(38, 46, 54)", "(39, 47, 56)").replace("[int(g[r, c]) for r, c in places]",
                                                                    "[int(g[r, c]) + 1 for r, c in places]")
    out = {}
    for name, source in (("general", GENERAL), ("broken", broken)):
        checker = Level1Checker(cfg, harness, episodes, ["tile_state"])
        _child, passed, dropped, info = validate(harness, [edit(source)], episodes, cfg, "vX", 1, log=lambda _m: None,
                                                 level1_checker=checker)
        out[name] = (passed, dropped, info["level1"])
    check(len(out["general"][0]) == 1 and out["general"][2]["results"][0]["verdict"] == "same"
          and "2" in out["general"][2]["results"][0]["later"], "a general version that does the same on Level 1 passes")
    check([d["stage"] for d in out["broken"][1]] == [general_skills.STAGE] and out["broken"][2]["dropped"] == 1,
          f"one that returns something else there is dropped: {out['broken'][1][0]['reason'] if out['broken'][1] else ''}")
    written = general_skills.written_calls
    check(written("f", ["x = [1, 2]\nassert f(x, k=3)", "On Level 2 use `f(target, k=[4, 5])`, not f(...) or gf(1)."], "def f(target):\n    pass\n",
                  ["f([True])"]) == ["f([1, 2], k=3)", "f([True], k=[4, 5])"]
          and general_skills.old_call("f([1], k=3)", "def f(target):\n    pass\n") == "f([1])",
          "calls written in tests and prompts are found and completed; the old skill gets them without the new arguments")
    say = {"op": "append", "target": "prompt", "name": "format", "rationale": "t", "source": "meta", "content": "placeholder"}
    later = {}
    for name, call in (("own positions", "tile_state(places=[(17, 23), (0, 0), (33, 39)])"),
                       ("Level 1's positions", "tile_state(places=[(r, c) for r in (38, 46, 54) for c in [38, 46, 54]])"),
                       ("the old places", "tile_state(places=[(38, 38), (38, 46), (38, 54), (46, 38), (46, 46), (46, 54), (54, 38), (54, 46), (54, 54)])")):
        checker = Level1Checker(cfg, harness, episodes, ["tile_state"])
        checker.texts = general_skills.texts_of([dict(say, content=f"On Level 2: call `{call}`.")])
        after = Harness("vX", "vP", 1, dict(harness.prompts), list(harness.steps), dict(harness.skills) | {"tile_state": GENERAL})
        later[name] = checker.later(edit(GENERAL), after)["2"]
    check(later["own positions"]["works"] and later["own positions"]["calls"] == ["tile_state(places=[(17, 23), (0, 0), (33, 39)])"],
          f"a skill that takes positions counts as working with the call the prompt gives it: {later['own positions']['results']}")
    check(not later["the old places"]["works"] and not later["Level 1's positions"]["works"],
          f"Level 1's positions on Level 2 do not count, the old skill does the same: {later['the old places']['results']}")
    checker = Level1Checker(cfg, harness, episodes, ["press_all"])
    _child, passed, _dropped, info = validate(harness, [edit(broken)], episodes, cfg, "vX", 1, log=lambda _m: None,
                                              level1_checker=checker)
    check(len(passed) == 1 and info["level1"]["checked"] == 0, "an edit of a skill that was not named is not held to it")


# ---------------------------------------------------------------------------
# 5. the loop and the measures
# ---------------------------------------------------------------------------


class FixGMeta:
    """Round 1: replaces the protected prompt (must be dropped) and appends to
    it. Round 2: another append."""

    model = "stub-meta"

    def __init__(self) -> None:
        self.seen: list[str] = []

    def complete(self, messages: list[dict[str, str]], max_tokens: int | None = None) -> Any:
        from harness.model import ModelResponse

        self.seen.append(messages[-1]["content"])
        n = len(self.seen)
        edits = [{"op": "append", "target": "prompt", "name": "strategy", "content": f"Added in reply {n}: check the {'left' if n == 1 else 'lower'} side.",
                  "rationale": "test"}]
        if n == 1:
            edits.insert(0, {"op": "edit", "target": "prompt", "name": "strategy", "content": "Something else.", "rationale": "test"})
        return ModelResponse(text=json.dumps({"analysis": "test", "edits": edits}), tokens_in=100, tokens_out=50, latency_ms=1)


def loop_checks(root: str) -> None:
    print("two rounds of the real loop from a start harness (#27)")
    from evolve import loop
    from evolve_run import start_from
    from scorer.tests23 import CellPlayer

    cfg = cfg_for("ft09", max_actions=8)
    cfg["seeds"], cfg["parallel_episodes"], cfg["snapshots"] = [1, 2], 2, [2]
    cfg["fix_g"]["protect_min_clears"] = 2
    start = seed_harness(cfg, {"strategy": PLAN}, {"tile_state": READER}, version="start")
    start.save(os.path.join(root, "baselines"))
    folder, meta, logged = os.path.join(root, "loop"), FixGMeta(), []
    start_from(os.path.join(root, "baselines", "start"), folder)
    win = "\n".join(f"action(6, x={x}, y={y})" for _a, x, y in WIN["ft09"])
    cells = ["print(tile_state())\n" + win, "print(tile_state())", "action(6, x=5, y=5)\naction(6, x=5, y=5)\naction(6, x=5, y=5)\naction(6, x=5, y=5)"]
    paths = loop.Paths(folder, title="tests27")
    archive = loop.run(cfg, paths, 2, lambda seed: CellPlayer(cells), lambda: meta, log=logged.append)
    rounds = {r["round"]: r for r in archive["rounds"]}
    check(archive["versions"][0]["n_clears"] == 2 and "PROTECTED TEXT (4 prompt lines)" in meta.seen[0]
          and "Level 1 in 2 of 2 episodes" in meta.seen[0], "round 1's Meta input lists the start version's four lines")
    one = rounds[1]["measures"]["fix_g"]
    check(one["dropped_protected_text"] == 1 and one["append_proposed"] == one["append_passed"] == 1
          and one["protected_lines"] == 4, "round 1: the replacement was dropped, the append passed")
    v1 = load_harness("v1", paths.harnesses)
    check(v1.prompts["strategy"].startswith(PLAN) and "Added in reply 1" in v1.prompts["strategy"], "v1 keeps the text and has the new line")
    check(set(one["other_level"]["tile_state"]) == {"1", "2"} and one["skills_fixed"] == ["tile_state"],
          "round 1: the skills with fixed positions and how each did per level")
    check("removes or rewords" in meta.seen[1] or "protected_text" in meta.seen[1], "round 2's Meta input shows the protected_text drop")
    check(all(v["fix_g"]["key_changes"]["turns"] > 0 and v["fix_g"]["protected_lines"] >= 4 for v in archive["versions"]),
          "every version has its protected lines and the block's use")
    check(any("protected text: 4 lines, 1 edits dropped" in line for line in logged), "the log line names both")
    n = len(meta.seen)
    loop.run(cfg, paths, 2, lambda seed: CellPlayer(cells), lambda: meta, log=lambda _m: None)
    check(len(meta.seen) == n, "running it again asks nothing")

    listed = {"regions": [[55, 3, 60, 8]], "cells": [[30, 19]]}
    check(fix_g.notes_use("rows 55-60 changed", listed) and fix_g.notes_use("stepping on (30, 19)", listed)
          and fix_g.notes_use("KEY CHANGES says so", listed) and not fix_g.notes_use("I moved left 55 times", listed),
          "a note counts as using the block when it names the region, the cell or the block")


# ---------------------------------------------------------------------------
# 6. leaks
# ---------------------------------------------------------------------------


def leak_checks(root: str) -> None:
    print("leak test: the #27 texts and sections")
    cfg = cfg_for("ft09")
    named = {"levels": [1, 2], "skills": {"tile_state": {"fixed": fixed_positions("tile_state", {"tile_state": READER}), "levels": {
        "1": {"results": {"works": 5}}, "2": {"results": {"returns nothing": 5}}}}}}
    texts = {"append format": protected.FORMAT_APPEND, "checks": fix_g.check_texts(cfg), "player text": key_changes.PLAYER_TEXT,
             "turn line": key_changes.STEP_LINE, "request": key_changes.ASK_LINE + key_changes.PLAYER_ASK_TEXT, "empty block": key_changes.NONE,
             "sections": general_skills.section(named)["text"] + protected.section([], cfg)["text"]}
    for game in GAMES:
        found = {name: leaks(game, text) for name, text in texts.items() if leaks(game, text)}
        check(not found, f"{game}: none in the fixed texts {found or ''}")
    words = re.compile(r"\b(ls20|ft09|vc33|switch|rotation|tile|lock|life|lives|bar|button)\b", re.IGNORECASE)
    fixed = " ".join(v for k, v in texts.items() if k != "sections")
    check(not words.search(fixed), "the fixed texts name no game and no game object")


# Independent of each other: `python -m scorer.tests27 protect block` runs
# some, so they can run side by side.
PARTS_OF_SUITE = {"config": config_checks, "protect": protect_checks, "block": block_checks, "general": general_checks,
                  "loop": loop_checks, "leaks": leak_checks}


def main(parts: list[str] | None = None) -> None:
    for name in parts or list(PARTS_OF_SUITE):
        root = tempfile.mkdtemp(prefix="t27_")
        try:
            PARTS_OF_SUITE[name](root)
        finally:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    import sys

    main(sys.argv[1:])
    print(f"#27 self-tests passed: {', '.join(sys.argv[1:]) or 'all'}")
