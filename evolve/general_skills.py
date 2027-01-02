"""Fix G, G3 (issue #27): skills that find things and do not rely on fixed
positions.

#18's ft09 v8 clears Level 1 in every episode with skills that read and click
fixed rows and columns; on Level 2 they are of no use. Four pieces, no model:

- fixed_positions(): the constant rows and columns a skill reads the grid at
  or clicks, from its source. A small constant propagation: a number counts
  when it reaches a grid index, a click, or a row/column argument of another
  skill through constants only (literals, lists, range, arithmetic, loops over
  them). One that depends on an argument or on the grid is not fixed. The
  screen's edges (0 and -1) are not positions.
- survey(): every skill called on up to `general_max_states` restored states
  of every level the run has reached: does it raise, return nothing, or act and
  change nothing (apart from what changes after every action)? Arguments come
  from the player's recorded calls, those on that level first. One outcome is
  not in the issue's list: a list whose items are all the same. #18's
  get_reference_pattern does not fail on Level 2, it says False for each of
  its eight positions. That counts as not working when on Level 1 the skill's
  list was not of that kind.
- section(): the skills that have fixed positions AND work on no state of a
  later level are named to the Meta LLM, which is asked for one edit that makes
  the skill find its objects or take positions as arguments.
- Level1Checker: such an edit must leave Level 1 as it was: on the parent's
  saved Level 1 states the new skill, called as the old one was, must return
  the same and leave the same screen. Otherwise it is dropped (`level1_broken`).

Fixed positions alone never drop an edit. Edits of other skills are not held
to the Level-1 check: correcting a wrong coordinate changes Level 1 on purpose.
"""

from __future__ import annotations

import ast
import itertools
import re
from typing import Any

import numpy as np

from evolve import levels
from evolve.action_loop import build_sandbox, fingerprint
from evolve.harness import Harness
from evolve.replay import api_at_state, replay, tool_calls
from evolve.state_change import _spread, takes_actions
from harness.trajectory import frame_hash

STAGE = "level1_broken"
FLAT = "returns one value over and over"
AS_OLD = "does what the old skill does"
MAX_CALLS = 6            # calls tried per state of a later level
FAILS = ("error", "returns nothing", "changes nothing", FLAT)
MAX_STATES = 5
MAX_VALUES = 64          # constants followed per expression
POSITION_ARG = re.compile(r"(^|_)(r|c|x|y|row|col|rows|cols|column|columns)(\d*)(_|$)|^(row|col)", re.IGNORECASE)
COL_ARG = re.compile(r"(^|_)(c|x|col|cols|column|columns)(\d*)(_|$)|^col", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Fixed positions, from the source
# ---------------------------------------------------------------------------
# An abstract value is a frozenset of ints (the constants it can be), a tuple
# of abstract values (a list or tuple), GRID (the screen), ROW (one row of it)
# or None (anything else).

GRID, ROW = "grid", "row"


def _join(values: list[Any]) -> Any:
    values = [v for v in values if v is not None]
    if not values:
        return None
    if any(isinstance(v, str) for v in values):
        return next(v for v in values if isinstance(v, str))
    if all(isinstance(v, frozenset) for v in values):
        out = frozenset().union(*values)
        return out if len(out) <= MAX_VALUES else None
    if all(isinstance(v, tuple) for v in values):
        return tuple(itertools.chain.from_iterable(values))[:MAX_VALUES]
    return None


class _Source:
    def __init__(self, function: ast.FunctionDef, signatures: dict[str, list[str]]) -> None:
        self.function, self.signatures = function, signatures
        self.env: dict[str, Any] = {}
        args = function.args
        self.params = {a.arg for a in args.posonlyargs + args.args + args.kwonlyargs}
        for _ in range(6):  # until nothing new is learned (nesting is shallow)
            before = dict(self.env)
            self._bind_all()
            if self.env == before:
                break
        self.found: dict[str, dict[str, set[int]]] = {"reads": {"rows": set(), "cols": set()},
                                                      "clicks": {"rows": set(), "cols": set()}}
        self._collect()

    # -- names ---------------------------------------------------------------

    def _bind_all(self) -> None:
        values: dict[str, list[Any]] = {}

        def bind(target: ast.AST, value: Any) -> None:
            if isinstance(target, ast.Name):
                values.setdefault(target.id, []).append(value)
            elif isinstance(target, (ast.Tuple, ast.List)):
                parts = value if isinstance(value, tuple) and len(value) == len(target.elts) else [None] * len(target.elts)
                for item, part in zip(target.elts, parts):
                    bind(item, part)

        def loop(target: ast.AST, iterable: ast.AST) -> None:
            seq = self.value(iterable)
            if not isinstance(seq, tuple) or not seq:
                bind(target, None)
            elif isinstance(target, (ast.Tuple, ast.List)):
                rows = [s for s in seq if isinstance(s, tuple) and len(s) == len(target.elts)]
                for i, item in enumerate(target.elts):
                    bind(item, _join([r[i] for r in rows]) if len(rows) == len(seq) else None)
            else:
                bind(target, _join(list(seq)))

        unknown: set[str] = set()
        for node in ast.walk(self.function):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    bind(target, self.value(node.value))
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                bind(node.target, self.value(node.value))
            elif isinstance(node, (ast.For, ast.comprehension)):
                loop(node.target, node.iter)
        for name, got in values.items():
            # an argument that is also assigned (g = grid() if g is None ...)
            # is the screen if any assignment says so; otherwise one unknown
            # assignment makes the name unknown
            if any(v == GRID for v in got if isinstance(v, str)):
                self.env[name] = GRID
            elif name in self.params or name in unknown or any(v is None for v in got):
                self.env[name] = None
            else:
                self.env[name] = _join(got)

    # -- expressions -----------------------------------------------------------

    def value(self, node: ast.AST | None) -> Any:
        if node is None:
            return None
        if isinstance(node, ast.Constant):
            return frozenset({node.value}) if isinstance(node.value, int) and not isinstance(node.value, bool) else None
        if isinstance(node, ast.Name):
            return self.env.get(node.id)
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            return tuple(self.value(e) for e in node.elts)[:MAX_VALUES]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            inner = self.value(node.operand)
            return frozenset(-v for v in inner) if isinstance(inner, frozenset) else None
        if isinstance(node, ast.BinOp):
            return self._binop(node)
        if isinstance(node, ast.IfExp):
            return _join([self.value(node.body), self.value(node.orelse)])
        if isinstance(node, ast.Subscript):
            return self._subscript(node)
        if isinstance(node, ast.Call):
            return self._call(node)
        return None

    def _binop(self, node: ast.BinOp) -> Any:
        left, right = self.value(node.left), self.value(node.right)
        ops = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b,
               ast.FloorDiv: lambda a, b: a // b, ast.Mod: lambda a, b: a % b}
        op = ops.get(type(node.op))
        if op is None or not (isinstance(left, frozenset) and isinstance(right, frozenset)):
            return None
        out = {op(a, b) for a in left for b in right if b or type(node.op) not in (ast.FloorDiv, ast.Mod)}
        return frozenset(out) if out and len(out) <= MAX_VALUES else None

    def _subscript(self, node: ast.Subscript) -> Any:
        base, index = self.value(node.value), node.slice
        if base == GRID:
            single = not isinstance(index, (ast.Slice, ast.Tuple))
            return ROW if single and not isinstance(self.value(index), tuple) else None
        if isinstance(base, tuple):
            if isinstance(index, ast.Slice):
                return base
            at = self.value(index)
            if isinstance(at, frozenset):
                return _join([base[i] for i in at if -len(base) <= i < len(base)])
            return _join(list(base))
        return None

    def _call(self, node: ast.Call) -> Any:
        name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else ""
        if isinstance(node.func, ast.Name):
            if name == "grid":
                return GRID
            if name == "int" and node.args:
                return self.value(node.args[0])
            if name == "range":
                ends = [self.value(a) for a in node.args]
                if not ends or not all(isinstance(e, frozenset) and len(e) == 1 for e in ends):
                    return None
                numbers = range(*(next(iter(e)) for e in ends))
                return tuple(frozenset({n}) for n in numbers) if len(numbers) <= MAX_VALUES else None
            if name in ("list", "tuple", "sorted", "reversed", "set") and node.args:
                return self.value(node.args[0])
            if name == "enumerate" and node.args:
                seq = self.value(node.args[0])
                return tuple((frozenset({i}), v) for i, v in enumerate(seq)) if isinstance(seq, tuple) else None
            if name == "zip":
                seqs = [self.value(a) for a in node.args]
                return tuple(zip(*seqs)) if seqs and all(isinstance(s, tuple) for s in seqs) else None
            return None
        if name in ("asarray", "array", "copy", "astype"):
            inner = [self.value(a) for a in node.args[:1]] + [self.value(node.func.value)]
            return GRID if GRID in [v for v in inner if isinstance(v, str)] else None
        if name == "product":  # itertools.product(rows, cols)
            seqs = [self.value(a) for a in node.args]
            if seqs and all(isinstance(s, tuple) for s in seqs):
                return tuple(itertools.islice(itertools.product(*seqs), MAX_VALUES))
        return None

    # -- where constants are used as positions ---------------------------------

    def _note(self, how: str, axis: str, node: ast.AST | None) -> None:
        if isinstance(node, ast.Slice):
            lower, upper = self.value(node.lower), self.value(node.upper)
            got = set(lower) if isinstance(lower, frozenset) else set()
            got |= {v - 1 if v > 0 else v for v in upper} if isinstance(upper, frozenset) else set()
        else:
            value = self.value(node)
            got = set(value) if isinstance(value, frozenset) else set()
        self.found[how][axis] |= {v for v in got if v not in (0, -1)}

    def _collect(self) -> None:
        for node in ast.walk(self.function):
            if isinstance(node, ast.Subscript):
                base = self.value(node.value)
                if base == GRID:
                    if isinstance(node.slice, ast.Tuple) and len(node.slice.elts) == 2:
                        self._note("reads", "rows", node.slice.elts[0])
                        self._note("reads", "cols", node.slice.elts[1])
                    else:
                        pair = self.value(node.slice) if not isinstance(node.slice, ast.Slice) else None
                        if isinstance(pair, tuple) and len(pair) == 2:  # g[pos]
                            for axis, part in zip(("rows", "cols"), pair):
                                if isinstance(part, frozenset):
                                    self.found["reads"][axis] |= {v for v in part if v not in (0, -1)}
                        else:
                            self._note("reads", "rows", node.slice)
                elif base == ROW:
                    self._note("reads", "cols", node.slice)
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                keywords = {k.arg: k.value for k in node.keywords if k.arg}
                if node.func.id == "action":
                    args = dict(zip(("a", "x", "y"), node.args)) | keywords
                    self._note("clicks", "cols", args.get("x"))
                    self._note("clicks", "rows", args.get("y"))
                elif node.func.id in self.signatures:
                    given = dict(zip(self.signatures[node.func.id], node.args)) | keywords
                    for arg, value in given.items():
                        if POSITION_ARG.search(arg):
                            self._note("reads", "cols" if COL_ARG.search(arg) else "rows", value)


def _function(source: str) -> ast.FunctionDef | None:
    try:
        return next((n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef)), None)
    except SyntaxError:
        return None


def fixed_positions(name: str, skills: dict[str, str]) -> dict[str, dict[str, list[int]]]:
    """{"reads": {"rows", "cols"}, "clicks": {"rows", "cols"}} of one skill;
    kinds and axes without a constant are left out ({} = none)."""
    function = _function(skills[name])
    if function is None:
        return {}
    signatures = {}
    for other, source in skills.items():
        node = _function(source)
        if node is not None and other != name:
            signatures[other] = [a.arg for a in node.args.posonlyargs + node.args.args]
    found = _Source(function, signatures).found
    return {how: {axis: sorted(v) for axis, v in axes.items() if v} for how, axes in found.items() if any(axes.values())}


def positions_text(found: dict[str, dict[str, list[int]]]) -> str:
    parts = []
    for how, verb in (("reads", "reads the grid at"), ("clicks", "clicks at")):
        axes = found.get(how)
        if axes:
            parts.append(verb + " " + " and ".join(
                f"fixed {axis} {', '.join(str(v) for v in values[:12])}{', ...' if len(values) > 12 else ''}"
                for axis, values in axes.items()))
    return "; ".join(parts)


# ---------------------------------------------------------------------------
# States of each level, and one call of a skill on one of them
# ---------------------------------------------------------------------------


def turn_levels(records: list[dict[str, Any]]) -> list[int]:
    """The level each turn of an episode started on."""
    out, done = [], 0
    for record in tool_calls(records):
        out.append(done + 1)
        for item, _before, after in levels.action_levels([record]):
            done = int(item.get("auto_reset_levels_completed", after))
        done = int(record.get("levels_completed", done))
    return out


def level_states(episodes: list[dict[str, Any]], level: int, name: str | None = None,
                 limit: int = MAX_STATES) -> list[dict[str, Any]]:
    """Up to `limit` turns that started on `level`, from different episodes
    where possible; turns where the player called `name` first."""
    queues: list[list[tuple[int, dict[str, Any], int]]] = []
    for wanted in ((True, False) if name else (None,)):
        for episode in episodes:
            records = tool_calls(episode["records"])
            turns = [i for i, n in enumerate(turn_levels(episode["records"])) if n == level]
            if wanted is not None:
                turns = [i for i in turns if bool((records[i].get("skill_calls") or {}).get(name)) == wanted]
            queues.append([(0 if wanted in (True, None) else 1, episode, i) for i in _spread(turns)])
    states = []
    for rank in (0, 1):
        mine = [q for q in queues if q and q[0][0] == rank]
        while mine and len(states) < limit:
            for queue in mine:
                if queue and len(states) < limit:
                    _rank, episode, index = queue.pop(0)
                    records = tool_calls(episode["records"])
                    states.append({
                        "seed": int(episode.get("seed", episode["episode"])), "turn": int(records[index]["turn"]),
                        "level": level, "frame_hash": records[index].get("frame_hash_before"),
                        "prefix": [(a["action"], a.get("args") or {}) for r in records[:index] for a in r.get("actions") or []]})
            mine = [q for q in mine if q]
    return states


def recorded_calls(harness: Harness, episodes: list[dict[str, Any]], cfg: dict[str, Any]) -> dict[str, dict[int, list[str]]]:
    """skill -> level -> the distinct argument lists the player called it with
    (as code), from replays of the episodes. Only arguments that can be written
    down again: numbers, text, lists of them; the screen becomes grid()."""
    out: dict[str, dict[int, list[str]]] = {}
    for episode in episodes:
        made = replay(episode["records"], harness, cfg, keep_args=True)
        for level, events in zip(turn_levels(episode["records"]), made.turn_events):
            for event in events:
                if event.get("args") is not None and event["depth"] == 0:
                    calls = out.setdefault(event["skill"], {}).setdefault(level, [])
                    if event["args"] not in calls:
                        calls.append(event["args"])
    return out


def _required(source: str) -> int:
    function = _function(source)
    if function is None:
        return 0
    args = function.args
    return len(args.posonlyargs + args.args) - len(args.defaults) + sum(1 for d in args.kw_defaults if d is None)


def calls_for(name: str, harness: Harness, recorded: dict[str, dict[int, list[str]]], level: int, limit: int = 3) -> list[str]:
    """Code that calls the skill: as the player did on this level, else on
    another one, else without arguments if it needs none."""
    mine = recorded.get(name) or {}
    args = mine.get(level) or [a for other in sorted(mine) for a in mine[other]]
    if not args and _required(harness.skills[name]) <= 0:
        args = [""]
    return [f"{name}({a})" for a in args[:limit]]


def _constants(tree: ast.AST) -> dict[str, ast.AST]:
    """Names the code sets to a literal, once."""
    found: dict[str, list[ast.AST]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            found.setdefault(node.targets[0].id, []).append(node.value)
    return {name: values[0] for name, values in found.items() if len(values) == 1 and _literal(values[0])}


def _literal(node: ast.AST) -> bool:
    try:
        return ast.literal_eval(node) is not ...  # "skill(...)" in prose is no call
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "grid" and not node.args


def _calls_in(text: str, name: str) -> list[tuple[ast.Call, dict[str, ast.AST]]]:
    """The calls of `name` in code or in prose."""
    try:
        tree = ast.parse(text)
        return [(n, _constants(tree)) for n in ast.walk(tree)
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == name]
    except SyntaxError:
        pass
    out = []
    for match in re.finditer(rf"(?<![\w.]){re.escape(name)}\(", text):
        depth = 0
        for end in range(match.end() - 1, min(len(text), match.end() + 1000)):
            depth += {"(": 1, ")": -1}.get(text[end], 0)
            if depth == 0:
                try:
                    out.append((ast.parse(text[match.start():end + 1], mode="eval").body, {}))
                except SyntaxError:
                    pass
                break
    return out


def written_calls(name: str, texts: list[str], old_source: str, recorded: list[str]) -> list[str]:
    """The calls of a skill that an edit set writes, as code that runs on its
    own. A name in place of a value ("target") gets the value the player used
    for that argument; a call that cannot be completed is left out."""
    function = _function(old_source)
    params = [a.arg for a in function.args.posonlyargs + function.args.args] if function else []
    known: dict[str, ast.AST] = {}
    for code in recorded:
        call = ast.parse(code, mode="eval").body
        for key, value in [*zip(params, call.args), *((k.arg, k.value) for k in call.keywords)]:
            known.setdefault(key, value)
    out: list[str] = []
    for text in texts:
        for call, constants in _calls_in(text, name):
            def filled(key: str | None, node: ast.AST) -> ast.AST | None:
                if isinstance(node, ast.Name):
                    node = constants.get(node.id) or known.get(key or "")
                return node if node is not None and _literal(node) else None

            args = [filled(params[i] if i < len(params) else None, a) for i, a in enumerate(call.args)]
            keywords = [(k.arg, filled(k.arg, k.value)) for k in call.keywords]
            if all(a is not None for a in args) and all(k and v is not None for k, v in keywords):
                code = f"{name}({', '.join([ast.unparse(a) for a in args] + [f'{k}={ast.unparse(v)}' for k, v in keywords])})"
                if code not in out:
                    out.append(code)
    return out


def old_call(code: str, old_source: str) -> str:
    """The same call without the arguments the old skill does not have."""
    function, call = _function(old_source), ast.parse(code, mode="eval").body
    params = [a.arg for a in function.args.posonlyargs + function.args.args]
    names = set(params) | {a.arg for a in function.args.kwonlyargs}
    if function.args.vararg is None:
        call.args = call.args[:len(params)]
    if function.args.kwarg is None:
        call.keywords = [k for k in call.keywords if k.arg in names]
    return ast.unparse(call)


def call_at(harness: Harness, code: str, name: str, state: dict[str, Any], cfg: dict[str, Any],
            regions: list | tuple = ()) -> dict[str, Any]:
    """One call of a skill from one restored state: what it raised, returned
    and changed (the every-step `regions` apart)."""
    out: dict[str, Any] = {k: state[k] for k in ("seed", "turn", "level")} | {"call": code}
    api = api_at_state(state["prefix"], cfg, seed=state["seed"], action_record=True, known_every_step=regions)
    if state["frame_hash"] and frame_hash(api.grid) != state["frame_hash"]:
        return out | {"result": "unverifiable", "why": "the replay did not reproduce the logged frame"}
    api.max_actions = api.max_resets = 10**9  # the per-turn cap still applies
    sandbox, counter, failed = build_sandbox(api, harness, float(cfg["budget"]["cell_time_limit_s"]))
    if name in failed:
        return out | {"result": "error", "why": failed[name]}
    counter.screen = lambda: api.grid
    used = api.actions_used
    api.begin_turn(0)
    api.restore(sandbox.namespace)
    counter.begin_cell()
    ran = sandbox.run(code, filename="<general-skills>")
    event = next((e for e in counter.events if e["skill"] == name and e["depth"] == 0), None)
    taken = api.recorder.records[used:]
    changed = any(r["changed"] for r in taken)
    value = next((fp for skill, fp in reversed(counter.trace) if skill == name), None)
    out |= {"actions": len(taken), "changed": changed, "returned": (event or {}).get("returned"), "value": value,
            "screen": frame_hash(api.grid), "levels_completed": api.levels_completed,
            "stopped_by": ran.stopped_by}
    if event is None or event["error"] or ran.error:
        return out | {"result": "error", "why": ((event or {}).get("error") or ran.error or "the skill was not called")[:160]}
    if taken:
        return out | {"result": "works" if changed else "changes nothing"}
    if out["returned"] != "value":
        return out | {"result": "returns nothing"}
    return out | {"result": FLAT if event.get("flat") else "works"}


def _count(rows: list[dict[str, Any]]) -> dict[str, int]:
    results: dict[str, int] = {}
    for row in rows:
        results[row["result"]] = results.get(row["result"], 0) + 1
    return results


def survey(harness: Harness, episodes: list[dict[str, Any]], cfg: dict[str, Any], regions: list | tuple = (),
           others: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Every skill on every level reached so far. `episodes` are the parent's;
    `others` (episodes of other versions) stand in for a level the parent did
    not reach."""
    limit = int((cfg.get("fix_g") or {}).get("general_max_states", MAX_STATES))
    recorded = recorded_calls(harness, episodes, cfg)
    reached: dict[int, list[dict[str, Any]]] = {}
    for group in (episodes, others or []):
        here: dict[int, list[dict[str, Any]]] = {}
        for episode in group:
            for level in set(turn_levels(episode["records"])):
                here.setdefault(level, []).append(episode)
        for level, found in here.items():
            reached.setdefault(level, found)
    out: dict[str, Any] = {"levels": sorted(reached), "skills": {}}
    for name in sorted(harness.skills):
        rows: dict[str, Any] = {}
        for level in sorted(reached):
            states = level_states(reached[level], level, name, limit)
            calls = calls_for(name, harness, recorded, level)
            if not calls:
                rows[str(level)] = {"states": len(states), "results": {}, "why": "no recorded call to take its arguments from"}
                continue
            got = [call_at(harness, calls[i % len(calls)], name, state, cfg, regions) for i, state in enumerate(states)]
            rows[str(level)] = {"states": len(states), "results": _count(got), "calls": got}
        out["skills"][name] = {"fixed": fixed_positions(name, harness.skills), "acts": takes_actions(harness, name),
                               "levels": rows}
    return out


def _works(results: dict[str, int], flat_on_level1: bool) -> int:
    """States it worked on; a repeated value counts if Level 1 gives one too."""
    return results.get("works", 0) + (results.get(FLAT, 0) if flat_on_level1 else 0)


def _flat_on_level1(skill: dict[str, Any]) -> bool:
    return bool(((skill["levels"].get("1") or {}).get("results") or {}).get(FLAT))


def fails_on(skill: dict[str, Any]) -> list[int]:
    """The levels after Level 1 where the skill worked on no state it ran on."""
    flat = _flat_on_level1(skill)
    return sorted(int(level) for level, row in skill["levels"].items()
                  if int(level) > 1 and not _works(row["results"], flat)
                  and any(row["results"].get(f) for f in FAILS))


def named(made: dict[str, Any]) -> list[str]:
    """The skills the Meta LLM is asked about: fixed positions, and of no use
    on a later level."""
    return [name for name, skill in made["skills"].items() if skill["fixed"] and fails_on(skill)]


# ---------------------------------------------------------------------------
# What the Meta LLM reads
# ---------------------------------------------------------------------------

HEAD = "SKILLS THAT DO NOT WORK ON A LATER LEVEL"
VALIDATE_TEXT = """\
- LEVEL 1 STAYS: an edit of a skill that the section "SKILLS THAT DO NOT WORK
  ON A LATER LEVEL" names is run next to the old skill, called the way the
  player called it, on saved Level 1 states. If it returns something else or
  leaves another screen, it is dropped (level1_broken).
"""


def section(made: dict[str, Any]) -> dict[str, Any]:
    """Measured facts, then the request. Empty text when no skill is named."""
    names = named(made)
    if not names:
        return {"names": [], "text": ""}
    reached = ", ".join(str(n) for n in made["levels"])
    lines = [f"{HEAD} (plain code ran every skill from saved states of each level reached: Level {reached})",
             "These skills use fixed rows and columns, and on a later level they worked from none of the states:"]
    for name in names:
        skill = made["skills"][name]
        flat = _flat_on_level1(skill)
        parts = []
        for level, row in sorted(skill["levels"].items(), key=lambda kv: int(kv[0])):
            ran = sum(row["results"].values())
            why = ", ".join(f"{what} x{n}" for what, n in row["results"].items()
                            if what != "works" and not (what == FLAT and flat))
            parts.append(f"Level {level}: worked from {_works(row['results'], flat)} of {ran} states" + (f" ({why})" if why else ""))
        lines.append(f"- {name}: {positions_text(skill['fixed'])}. " + "; ".join(parts) + ".")
    lines += [
        "REQUIRED: one of your edits must make one of these skills general. Edit it under its own name so that it finds "
        "its objects on the screen (for example with objects()) or takes the positions as arguments. Other fixed "
        "numbers in place of these are not general.",
        "Every call the player made before must still work and do exactly the same on Level 1, so give new arguments "
        "default values and keep the form of what it returns."]
    return {"names": names, "text": "\n".join(lines)}


# ---------------------------------------------------------------------------
# Validate: Level 1 stays as it was
# ---------------------------------------------------------------------------


def texts_of(edits: list[dict[str, Any] | None]) -> list[str]:
    """What an edit set (normalised) writes, where its calls are looked for."""
    return [str(e[key]) for e in edits if e for key in ("test", "content") if e.get(key)]


class Level1Checker:
    """One per Validate call. `names`: the skills the round's section named."""

    def __init__(self, cfg: dict[str, Any], parent: Harness, episodes: list[dict[str, Any]], names: list[str],
                 regions: list | tuple = ()) -> None:
        self.cfg, self.parent, self.episodes, self.names = cfg, parent, episodes, set(names)
        self.regions = regions
        self.limit = int((cfg.get("fix_g") or {}).get("general_max_states", MAX_STATES))
        self._recorded: dict[str, dict[int, list[str]]] | None = None
        self.texts: list[str] = []  # what the round's edit set writes, set by Validate
        self.results: list[dict[str, Any]] = []

    @property
    def recorded(self) -> dict[str, dict[int, list[str]]]:
        if self._recorded is None:
            self._recorded = recorded_calls(self.parent, self.episodes, self.cfg)
        return self._recorded

    def applies_to(self, edit: dict[str, Any]) -> bool:
        return edit["target"] == "skill" and edit["op"] == "edit" and edit.get("name") in self.names

    def check(self, edit: dict[str, Any], harness: Harness) -> dict[str, Any]:
        """The Level-1 comparison (it decides), and how the new skill does on
        the later levels (recorded only)."""
        name = edit["name"]
        rows = []
        for i, state in enumerate(level_states(self.episodes, 1, name, self.limit)):
            calls = calls_for(name, self.parent, self.recorded, 1)
            if not calls:
                break
            call = calls[i % len(calls)]
            where = {"seed": state["seed"], "turn": state["turn"], "call": call}
            old = call_at(self.parent, call, name, state, self.cfg, self.regions)
            if old["result"] in ("unverifiable", "error"):
                rows.append(where | {"verdict": "unverifiable", "why": old.get("why")})
                continue
            new = call_at(harness, call, name, state, self.cfg, self.regions)
            if new["result"] == "error":
                differs = ["it raises"]
            else:
                differs = [what for what, k in (("what it returns", "value"), ("the screen it leaves", "screen"),
                                                ("levels completed", "levels_completed")) if new.get(k) != old.get(k)]
            rows.append(where | {"verdict": "differs" if differs else "same", "differs": differs, "why": new.get("why")})
        broken = [r for r in rows if r["verdict"] == "differs"]
        same = [r for r in rows if r["verdict"] == "same"]
        verdict = "broken" if broken else "same" if same else "unverifiable"
        if broken:
            what = "; ".join(dict.fromkeys(d for r in broken for d in r["differs"]))
            why = next((f" ({r['why']})" for r in broken if r.get("why")), "")
            summary = (f"not the same as the old skill on {len(broken)} of {len(broken) + len(same)} saved Level 1 states: "
                       f"{what}{why}")
        else:
            summary = (f"the same as the old skill on {len(same)} saved Level 1 states" if same else
                       "could not be compared with the old skill on any saved Level 1 state")
        outcome = {"verdict": verdict, "summary": summary, "states": rows, "later": self.later(edit, harness),
                   "fixed": fixed_positions(name, harness.skills)}
        self.results.append({"id": edit.get("id"), "name": name, **outcome})
        return outcome

    def later(self, edit: dict[str, Any], harness: Harness) -> dict[str, Any]:
        """level -> how the new skill does from the parent's states there. The
        calls: the player's recorded ones, then those the edit set itself
        writes (its tests, prompts, steps, other skills), which is where a
        skill that takes positions as arguments gets them. A call counts as
        working only if the old skill, called the same way without the new
        arguments, does not do the same: on Level 2, Level 1's positions can
        hit something too, with the old skill as well."""
        name = edit["name"]
        out: dict[str, Any] = {}
        for level in sorted({n for e in self.episodes for n in turn_levels(e["records"]) if n > 1}):
            recorded = calls_for(name, harness, self.recorded, level)
            calls = list(dict.fromkeys(recorded + written_calls(
                name, [str(edit.get("test") or ""), *self.texts], self.parent.skills[name], recorded)))[:MAX_CALLS]
            rows = []
            for state in level_states(self.episodes, level, name, self.limit):
                got = None
                for call in calls:
                    new = call_at(harness, call, name, state, self.cfg, self.regions)
                    if new["result"] == "works":
                        old = call_at(self.parent, old_call(call, self.parent.skills[name]), name, state, self.cfg, self.regions)
                        if old["result"] != "error" and (old.get("value"), old["screen"]) == (new.get("value"), new["screen"]):
                            new["result"] = AS_OLD
                    if got is None or new["result"] == "works":
                        got = new
                    if new["result"] == "works":
                        break
                if got is not None:
                    rows.append(got)
            results = _count(rows)
            out[str(level)] = {"states": len(rows), "results": results, "works": bool(results.get("works")),
                               "calls": sorted({r["call"] for r in rows if r["result"] == "works"})}
        return out

    def info(self) -> dict[str, Any]:
        return {"named": sorted(self.names), "checked": len(self.results),
                "dropped": sum(1 for r in self.results if r["verdict"] == "broken"),
                "unverifiable": sum(1 for r in self.results if r["verdict"] == "unverifiable"),
                "general": sum(1 for r in self.results if r["verdict"] == "same"
                               and any(row["works"] for row in r["later"].values())),
                "results": self.results}
