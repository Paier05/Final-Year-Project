"""Stage 3 · Validate: tests, replay, merge-equivalence. Failing edits are dropped.

Edits are tried one at a time, in order, each on top of the edits that already
passed. An edit is kept only if every check that applies to it passes:

1. **applies** -- it is well formed and fits the harness (no such step, core
   prompt deleted, name clash with the sandbox API, ...).
2. **static tests** -- skills: pass the sandbox's AST rules, define exactly the
   named function, carry a docstring, stay under the line cap. Prompts and
   steps: size limits, the reply format still asks for a python block, the step
   count stays in range. Always: the rendered system prompt stays under its cap.
3. **load test** -- every skill of the edited harness loads in a live sandbox.
4. **replay** (skills only; text edits cannot be replayed without a model):
   the parent's episodes are re-run cell by cell, with no model, under the
   edited harness and compared with the parent's own replay.
   - add from a promoted helper: the inline `def` is stripped from the cells so
     the skill runs instead; behaviour must be identical, and the skill must
     actually have been called.
   - delete: behaviour must be identical (the skill was not needed).
   - merge: calls to the merged names are renamed to the survivor; behaviour
     must be identical -- this is the merge-equivalence check.
   - add (new) / edit: up to the first point where behaviour diverges, the
     edited harness must not raise where the parent did not.
5. **skill test** -- for skills from the Meta LLM, the edit's own test snippet
   runs on real recorded states (start / middle / late of an episode) and must
   not raise.
6. **fact-check** (#12) -- the factual claims in the edit's text (prompt,
   step, or skill code and docstring) are tested against the game
   (evolve/factcheck.py). A false claim drops the edit; unverifiable claims
   keep it, flagged in the CHANGELOG.
7. **skill-name check** (#14) -- every text of the harness *with this edit
   applied* (prompts, steps, skill docstrings, skill code) may name only
   skills that exist in it, or sandbox built-ins (evolve/skill_names.py). An
   edit that leaves a missing name is dropped: a prompt naming a skill nobody
   added, or a delete, merge or rename that leaves the old name in a prompt.
   Runs second, right after the static tests, because it is cheap. An edit
   that fails only this check is retried once the other edits of the set have
   been tried, so text may name a skill that a later edit of the same set
   adds, and a delete may precede the edit that removes the name.
8. **repeat check** (#16) -- before anything else: an edit that repeats one
   rejected earlier in this game's run (rejected_edits.jsonl, evolve/
   rejected.py) is dropped, with the id of the edit it repeats.
9. **state-change check** (#16) -- last: an action-taking skill whose
   actions change nothing from any restored state of the parent's episodes
   is dropped; if no state could be checked it is kept and flagged
   (evolve/state_change.py).
10. **cite check** (#20, C3, only if the config turns it on) -- right after
   the fact-check: a Meta LLM edit whose extracted claims state a game goal
   or rule must cite, in its rationale, a step or a line of the measured
   facts the Meta LLM was shown; one that cites nothing that exists is
   dropped as `uncited_claim` (evolve/fix_c.py).
11. **compose check** (#25, Fix F, only if the config turns it on) -- last,
   for a compose edit, which also passes every check an add of a new skill
   does: the composed skill must call every listed part (a static test) and
   must not be weaker than its parts in the states where the player used
   them (evolve/compose.py); else it is dropped as `compose_weaker`.

12. **protected text** (#27, G1, only if the config turns it on) -- right
   after "applies": an edit that removes or rewords a protected prompt line is
   dropped as `protected_text` (evolve/protected.py). What an edit must keep is
   left out of what the repeat check compares and the fact-check reads.
13. **Level-1 check** (#27, G3, only if the config turns it on) -- last: an
   edit of a skill the round's section named must do on saved Level 1 states
   what the old skill did, else it is dropped as `level1_broken`
   (evolve/general_skills.py).

#25 also adds a skill restored from the archive (`from_archive`), checked like
any other add. The repeat check would drop one from a rejected version; it is
let through when a compose edit of the same set uses it as a part, and dropped
as a repeat after all if no such compose edit passes (the set is then
validated again without it). A compose edit that comes before the add of its
part waits for it, as an edit that fails only the skill-name check does.
"""

from __future__ import annotations

import ast
from typing import Any, Callable

from evolve.action_loop import action_record_cfg, build_sandbox
from evolve import compose as compose_mod
from evolve import general_skills, key_changes
from evolve import protected as protected_mod
from evolve.edits import COMPOSE, EditError, MissingPart, Workspace, apply_edit, describe, normalise
from evolve.factcheck import FactChecker, meta_facing_reason
from evolve.fix_c import CiteChecker
from evolve.harness import Harness
from evolve.rejected import DEFAULT_SIMILARITY, RejectedStore
from evolve.replay import ReplayResult, api_at_state, replay, states_along
from evolve import skill_names
from evolve.sandbox import SandboxViolation, check_source, strip_function_defs
from evolve.state_change import StateChangeChecker, applies_to


class _Rename(ast.NodeTransformer):
    def __init__(self, mapping: dict[str, str]) -> None:
        self.mapping = mapping

    def visit_Name(self, node: ast.Name) -> ast.Name:
        if node.id in self.mapping and isinstance(node.ctx, ast.Load):
            node.id = self.mapping[node.id]
        return node


def make_transform(edit: dict[str, Any]) -> Callable[[str], str] | None:
    strip = edit.get("replay_strip") or []
    rename = edit.get("replay_rename") or {}
    if edit["target"] == "skill" and edit["op"] == "merge":
        rename = {n: edit["name"] for n in edit.get("names", []) if n != edit["name"]} | rename
    if not strip and not rename:
        return None

    def transform(code: str) -> str:
        for name, key in strip:
            code = strip_function_defs(code, name, key)
        if rename:
            try:
                tree = _Rename(rename).visit(ast.parse(code))
                code = ast.unparse(tree)
            except SyntaxError:
                pass
        return code

    return transform


# ---------------------------------------------------------------------------
# Individual checks. Each returns (ok, message).
# ---------------------------------------------------------------------------


def static_tests(harness: Harness, edit: dict[str, Any], cfg: dict[str, Any]) -> tuple[bool, str]:
    limits = cfg["validate"]
    target, op = edit["target"], edit["op"]
    if target == "skill" and op != "delete":
        name, source = edit["name"], edit["content"]
        try:
            tree = check_source(source)
        except SandboxViolation as error:
            return False, f"sandbox rules: {error}"
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
        others = [n for n in tree.body if not isinstance(n, ast.FunctionDef)
                  and not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
        if [f.name for f in functions] != [name]:
            return False, f"source must define exactly one top-level function named {name!r}"
        if others:
            return False, "source may contain only the function (no top-level statements)"
        if ast.get_docstring(functions[0]) is None:
            return False, "skill has no docstring (the player only sees signature + docstring)"
        if len(source.strip().splitlines()) > int(limits["max_skill_lines"]):
            return False, f"skill longer than {limits['max_skill_lines']} lines"
        if op == COMPOSE:  # #25
            ok, message = compose_mod.static_check(edit)
            if not ok:
                return False, message
    if target == "prompt":
        for key, text in harness.prompts.items():
            if len(text) > int(limits["max_prompt_chars"]):
                return False, f"prompt {key!r} is {len(text)} chars (> {limits['max_prompt_chars']})"
        if "```python" not in harness.prompts.get("format", ""):
            return False, "the format prompt no longer asks for a ```python block"
    if target == "step":
        n = len(harness.steps)
        if not int(limits["min_steps"]) <= n <= int(limits["max_steps"]):
            return False, f"{n} steps (allowed {limits['min_steps']}..{limits['max_steps']})"
        for index, step in enumerate(harness.steps, start=1):
            if not step.strip():
                return False, f"step {index} is empty"
            if len(step) > int(limits["max_step_chars"]):
                return False, f"step {index} is {len(step)} chars (> {limits['max_step_chars']})"
    rendered = harness.render_system(int(cfg["budget"]["actions_per_turn"]), action_record_cfg(cfg) is not None,
                                     key_changes.STEP_LINE if key_changes.settings(cfg) else None)
    if len(rendered) > int(limits["max_system_chars"]):
        return False, f"system prompt would be {len(rendered)} chars (> {limits['max_system_chars']})"
    return True, f"static ok (system prompt {len(rendered)} chars)"


def load_test(harness: Harness, cfg: dict[str, Any]) -> tuple[bool, str]:
    api = api_at_state([], cfg)
    _sandbox, _counter, failed = build_sandbox(api, harness, float(cfg["budget"]["cell_time_limit_s"]))
    if failed:
        name, error = next(iter(failed.items()))
        return False, f"skill {name} fails to load: {error}"
    return True, f"all {len(harness.skills)} skills load"


def _compare(base: ReplayResult, cand: ReplayResult) -> tuple[int, int | None]:
    """(turns compared, first turn index where the candidate diverged)."""
    # Only turns the parent itself reproduced, and only up to its own first
    # divergence: after that the two runs are on different game states.
    limit = len(base.reproduced)
    if False in base.reproduced:
        limit = base.reproduced.index(False)
    for i in range(min(limit, len(cand.reproduced))):
        if not cand.reproduced[i]:
            return limit, i
    if len(cand.reproduced) < limit:
        return limit, len(cand.reproduced)
    return limit, None


def replay_test(
    harness: Harness, edit: dict[str, Any], episodes: list[dict[str, Any]],
    baselines: dict[int, ReplayResult], cfg: dict[str, Any],
) -> tuple[bool, str, dict[str, Any]]:
    if edit["target"] != "skill":
        return True, "n/a (text edit: replay cannot test model behaviour)", {}
    transform = make_transform(edit)
    op, name = edit["op"], edit.get("name")
    # Adding a function, deleting an unused one and merging equivalent ones
    # must not change behaviour at all. Only an edit may, on purpose.
    must_match = op in ("add", "delete", "merge", COMPOSE)
    detail: dict[str, Any] = {"episodes": []}
    exercised = 0
    for episode in episodes:
        base = baselines[episode["episode"]]
        cand = replay(episode["records"], harness, cfg, transform=transform)
        compared, diverged = _compare(base, cand)
        calls = cand.skill_calls.get(name, 0) if name else 0
        exercised += calls
        detail["episodes"].append(
            {"episode": episode["episode"], "turns_compared": compared,
             "diverged_at": diverged, "skill_calls": calls}
        )
        if must_match and diverged is not None:
            what = "merge is not behaviour-equivalent" if op == "merge" else "behaviour changed"
            return False, f"{what}: episode {episode['episode']} diverges at turn {diverged}", detail
        if op == "merge":
            # Same actions is not enough: compare what the skills *returned*,
            # call by call, on the real recorded inputs.
            merged = set(edit.get("names") or []) | {name}
            before = [fp for skill, fp in base.trace if skill in merged]
            after = [fp for skill, fp in cand.trace if skill == name]
            if before != after:
                first = next(
                    (i for i, (b, a) in enumerate(zip(before, after)) if b != a),
                    min(len(before), len(after)),
                )
                return False, (
                    f"merge is not behaviour-equivalent: episode {episode['episode']}, "
                    f"call {first} of {len(before)} returns a different value"
                ), detail
        if not must_match and diverged is not None:
            if diverged < len(cand.errors) and cand.errors[diverged] and not base.errors[diverged]:
                return False, (
                    f"edited skill raises where the parent did not: episode "
                    f"{episode['episode']} turn {diverged}"
                ), detail
    if op == "add" and edit.get("replay_strip") and exercised == 0:
        return False, "promoted helper was never exercised by replay (check is vacuous)", detail
    if op == "merge" and exercised == 0:
        detail["note"] = "merge-equivalence vacuous: merged skills never called in replay"
    return True, (
        f"replay ok over {len(episodes)} episodes"
        + (f", skill called {exercised} times" if name else "")
    ), detail


def skill_test(
    harness: Harness, edit: dict[str, Any], states: list[tuple[str, list]], cfg: dict[str, Any]
) -> tuple[bool, str]:
    if edit["target"] != "skill" or edit["op"] == "delete" or edit.get("source") != "meta":
        return True, "n/a"
    test = edit.get("test")
    if not test or not str(test).strip():
        if edit.get("from_archive"):  # #25: a v0 skill or a promoted helper never had one
            return True, "n/a (restored from the archive, which has no test for it; it was played as it is)"
        return False, "no test snippet provided"
    for label, prefix in states:
        api = api_at_state(prefix, cfg)
        sandbox, _counter, failed = build_sandbox(api, harness, float(cfg["budget"]["cell_time_limit_s"]))
        if failed:
            return False, f"skills fail to load: {failed}"
        result = sandbox.run(str(test), filename="<test>")
        if result.error:
            return False, f"test fails at state '{label}': {result.error}"
    return True, f"test passes on {len(states)} recorded states"


# ---------------------------------------------------------------------------


def validate(
    parent: Harness,
    raw_edits: list[dict[str, Any]],
    episodes: list[dict[str, Any]],
    cfg: dict[str, Any],
    version: str,
    round_index: int,
    log: Callable[[str], None] = print,
    factchecker: FactChecker | None = None,
    rejected: RejectedStore | None = None,
    state_checker: StateChangeChecker | None = None,
    cite_checker: CiteChecker | None = None,
    skill_archive: dict[str, dict[str, Any]] | None = None,
    compose_checker: "compose_mod.ComposeChecker | None" = None,
    protected: list[dict[str, Any]] | None = None,
    level1_checker: "general_skills.Level1Checker | None" = None,
) -> tuple[Harness, list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    ws = Workspace.from_parent(parent, version, round_index)
    threshold = float((cfg.get("rules") or {}).get("reject_similarity", DEFAULT_SIMILARITY))
    repeats: list[dict[str, Any]] = []
    baselines = {e["episode"]: replay(e["records"], parent, cfg) for e in episodes}
    fidelity = {
        e: {"turns": b.turns, "reproduced": b.n_reproduced, "first_divergence": b.first_divergence}
        for e, b in baselines.items()
    }
    longest = max(episodes, key=lambda e: len(e["records"]))
    states = states_along(longest["records"], cfg, tuple(cfg["validate"]["test_state_fractions"]))

    passed: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []
    normalised: list[tuple[str, str, Any, dict[str, Any] | None]] = []
    for index, raw in enumerate(raw_edits, start=1):
        edit_id = f"r{round_index}-e{index}"
        source = raw.get("source", "meta") if isinstance(raw, dict) else "meta"
        try:
            edit = normalise(raw, source, archive=skill_archive, compose=compose_checker is not None,
                             append=protected is not None)
            edit["id"] = edit_id
        except EditError as error:
            dropped.append({"id": edit_id, "source": source, "what": str(raw)[:120],
                            "stage": "applies", "reason": f"malformed: {error}", "edit": raw})
            edit = None
        normalised.append((edit_id, source, raw, edit))
    if level1_checker is not None:  # #27
        level1_checker.texts = general_skills.texts_of([edit for *_x, edit in normalised])

    def drop_repeat(edit: dict[str, Any], found: tuple[dict[str, Any], float], note: str = "") -> None:
        earlier, score = found
        reason = (f"repeats rejected edit {earlier['id']} (round {earlier['round']}, "
                  f"{earlier['rejected_by'].split(':')[0]}); similarity {score:.2f}{note}")
        log(f"    drop {edit['id']} [{edit['source']}] {describe(edit)}: {reason}")
        dropped.append({"id": edit["id"], "source": edit["source"], "what": describe(edit), "stage": "repeat",
                        "reason": reason, "edit": edit, "repeat_of": earlier["id"],
                        "similarity": round(score, 4), "checks": [{"check": "repeat", "result": reason}]})
        repeats.append({"id": edit["id"], "repeat_of": earlier["id"], "similarity": round(score, 4),
                        "earlier_rejected_by": earlier["rejected_by"]})

    # Repeats go first: a rejected edit is not re-tested (#16). #25: compose
    # edits are looked at before archive imports, which they can exempt.
    keep = [p["line"] for p in protected or []]  # #27: what a prompt edit had to keep is no repeat
    exempt: dict[str, tuple[dict[str, Any], float]] = {}
    let_through: list[str] = []
    if rejected is not None:
        for imports in (False, True):
            for i, (edit_id, source, raw, edit) in enumerate(normalised):
                if edit is None or bool(edit.get("from_archive")) != imports:
                    continue
                found = rejected.match(edit, parent, threshold, keep)
                if found is None:
                    continue
                if imports and any(e is not None and e["op"] == COMPOSE and edit["name"] in e["parts"]
                                   for *_x, e in normalised):
                    exempt[edit_id] = found
                    let_through.append(edit_id)
                    log(f"    {edit_id} {describe(edit)} repeats {found[0]['id']}: let through as a part of a compose "
                        "edit of this set")
                    continue
                drop_repeat(edit, found)
                normalised[i] = (edit_id, source, raw, None)
    if factchecker is not None:
        # One extraction call for every edit of this attempt.
        factchecker.prepare([dict(e, asserts=protected_mod.new_text(e, protected))
                             if protected and e["target"] == "prompt" and e.get("content") else e
                             for *_x, e in normalised if e is not None])

    # Names the parent already gets wrong are not this round's edits' doing
    # (v0 has none; see the audit in WORK_LOG-14.md).
    names_parent = skill_names.check_harness(parent)
    names_checked: list[str] = []
    names_rejected: list[dict[str, Any]] = []

    # #25: the names a waiting compose edit may still get from this set
    importing = {e["name"] for *_x, e in normalised if e is not None and e.get("from_archive")}

    def attempt(base: Workspace, edit: dict[str, Any]) -> dict[str, Any]:
        """Run every check for one edit on top of `base`. `trial` in the
        result is the workspace with the edit applied, if it passed."""
        trial = base.clone()
        checks: list[dict[str, str]] = []
        out: dict[str, Any] = {"ok": False, "checks": checks, "detail": {}, "facts": None, "missing": []}

        def fail(stage: str, reason: str) -> dict[str, Any]:
            return out | {"stage": stage, "reason": reason}

        try:
            apply_edit(trial, edit)
        except MissingPart as error:
            return fail("applies", str(error)) | {"waits": set(error.names) <= importing}
        except EditError as error:
            return fail("applies", str(error))
        checks.append({"check": "applies", "result": "ok"})
        if protected and edit["target"] == "prompt":  # #27
            ok, message = protected_mod.check(base.harness, trial.harness, protected)
            checks.append({"check": "protected text", "result": message})
            if not ok:
                return fail(protected_mod.STAGE, message)

        ok, message = static_tests(trial.harness, edit, cfg)
        checks.append({"check": "static tests", "result": message})
        if not ok:
            return fail("static tests", message)

        missing = skill_names.new_violations(
            skill_names.check_harness(base.harness), skill_names.check_harness(trial.harness)
        )
        out["names_checked"] = True
        if missing:
            out["missing"] = missing
            message = skill_names.describe(missing)
            checks.append({"check": "skill-name check", "result": message})
            return fail("skill-name check", message)
        checks.append({"check": "skill-name check", "result": "every name used like a skill exists"})

        if edit["target"] == "skill":
            ok, message = load_test(trial.harness, cfg)
            checks.append({"check": "load test", "result": message})
            if not ok:
                return fail("load test", message)
        ok, message, detail = replay_test(trial.harness, edit, episodes, baselines, cfg)
        out["detail"] = detail
        checks.append({"check": "replay" if edit["op"] != "merge" else "replay + merge-equivalence",
                       "result": message})
        if not ok:
            return fail("replay", message)
        ok, message = skill_test(trial.harness, edit, states, cfg)
        checks.append({"check": "skill test", "result": message})
        if not ok:
            return fail("skill test", message)
        if factchecker is not None:
            facts = factchecker.check(edit, trial.harness, states)
            out["facts"] = facts
            checks.append({"check": "fact-check", "result": facts["summary"]})
            if facts["verdict"] == "false":
                return fail("fact-check", meta_facing_reason(facts))
        if cite_checker is not None:
            cited = cite_checker.check(edit, out["facts"])
            out["cite"] = cited
            checks.append({"check": "cite-check", "result": cited["summary"]})
            if cited["verdict"] == "uncited":
                return fail("cite-check", cited["reason"])
        if state_checker is not None and applies_to(edit, trial.harness):
            outcome = state_checker.check(edit, trial.harness)
            out["state_change"] = outcome
            checks.append({"check": "state-change", "result": outcome["summary"]})
            if outcome["verdict"] == "no change":
                return fail("state-change", outcome["summary"])
        if edit["op"] == COMPOSE and compose_checker is not None:  # #25
            outcome = compose_checker.check(edit, trial.harness, baselines, states,
                                            int(longest.get("seed") or longest["episode"]))
            out["compose"] = outcome
            checks.append({"check": "compose", "result": outcome["summary"]})
            if outcome["verdict"] == "weaker":
                return fail(compose_mod.STAGE, outcome["summary"])
        if level1_checker is not None and level1_checker.applies_to(edit):  # #27
            outcome = level1_checker.check(edit, trial.harness)
            out["level1"] = outcome
            checks.append({"check": "Level 1", "result": outcome["summary"]})
            if outcome["verdict"] == "broken":
                return fail(general_skills.STAGE, outcome["summary"])
        return out | {"ok": True, "trial": trial}

    def waits(result: dict[str, Any]) -> bool:
        return not result["ok"] and (result["stage"] == "skill-name check" or bool(result.get("waits")))

    def settle(edit_id: str, source: str, edit: dict[str, Any], result: dict[str, Any]) -> None:
        what = describe(edit)
        if result.get("names_checked") and edit_id not in names_checked:
            names_checked.append(edit_id)
        if result["ok"]:
            facts = result["facts"]
            log(f"    pass {edit_id} [{source}] {what}" + (f" ({facts['summary']})" if facts else ""))
            passed.append({"id": edit_id, "source": source, "what": what, "edit": edit,
                           "rationale": edit.get("rationale", ""), "checks": result["checks"],
                           "replay_detail": result["detail"], "factcheck": facts,
                           **({"state_change": result["state_change"]} if result.get("state_change") else {}),
                           **({"compose": result["compose"]} if result.get("compose") else {}),
                           **({"level1": result["level1"]} if result.get("level1") else {}),
                           **({"cite_check": result["cite"]} if result.get("cite") else {})})
            return
        log(f"    drop {edit_id} [{source}] {what}: {result['reason']}")
        item = {"id": edit_id, "source": source, "what": what, "stage": result["stage"],
                "reason": result["reason"], "edit": edit, "checks": result["checks"]}
        if result["stage"] == "fact-check":
            item["factcheck"] = result["facts"]
        if result.get("state_change"):
            item["state_change"] = result["state_change"]
        if result.get("cite"):
            item["cite_check"] = result["cite"]
        if result.get("compose"):
            item["compose"] = result["compose"]
        if result.get("level1"):
            item["level1"] = result["level1"]
        if result["stage"] == "skill-name check":
            item["missing_names"] = result["missing"]
            names_rejected.append({"id": edit_id, "source": source, "what": what,
                                   "missing": result["missing"]})
        dropped.append(item)

    def sweep(ws: Workspace) -> Workspace:
        # First pass, in order. An edit that fails only the skill-name check
        # waits: a later edit of the same set may add the skill it names, or
        # remove the text that names the skill it deletes. So does a compose
        # edit whose part the set restores later (#25).
        waiting: list[tuple[str, str, dict[str, Any], dict[str, Any]]] = []
        for edit_id, source, _raw, edit in normalised:
            if edit is None:
                continue
            result = attempt(ws, edit)
            if waits(result):
                log(f"    hold {edit_id} [{source}] {describe(edit)}: {result['reason']} "
                    "(retried after the other edits)")
                waiting.append((edit_id, source, edit, result))
                continue
            if result["ok"]:
                ws = result["trial"]
            settle(edit_id, source, edit, result)
        # Retry the waiting edits until none of them newly passes.
        progress = True
        while waiting and progress:
            progress = False
            for item in list(waiting):
                edit_id, source, edit, _old = item
                result = attempt(ws, edit)
                if waits(result):
                    waiting[waiting.index(item)] = (edit_id, source, edit, result)
                    continue
                if result["ok"]:
                    ws = result["trial"]
                    progress = True
                waiting.remove(item)
                settle(edit_id, source, edit, result)
        for edit_id, source, edit, result in waiting:
            settle(edit_id, source, edit, result)
        return ws

    # #25: a restored skill let through the repeat check only as a part of a
    # compose edit goes if no compose edit that uses it passed. The rest of the
    # set is then checked again from the start: it was checked on top of it.
    start, dropped_before = ws, list(dropped)
    counts = [(c, len(c.results)) for c in (state_checker, compose_checker, level1_checker) if c is not None]
    while True:
        ws = sweep(start)
        orphans = [p["edit"] for p in passed if p["id"] in exempt and not any(
            q["edit"]["op"] == COMPOSE and p["edit"]["name"] in q["edit"]["parts"] for q in passed)]
        if not orphans:
            break
        names = {e["name"] for e in orphans}
        # The compose edits that would have used it keep the reason they were
        # dropped for; without the restored skill they could only fail again.
        kept = [d for d in dropped if isinstance(d.get("edit"), dict) and d["edit"].get("op") == COMPOSE
                and names & set(d["edit"].get("parts") or []) and d not in dropped_before]
        gone = {e["id"] for e in orphans} | {d["id"] for d in kept}
        passed.clear()
        dropped[:] = dropped_before + kept
        names_checked.clear()
        names_rejected.clear()
        for checker, n in counts:
            checker.results[n:] = [r for r in checker.results[n:] if r["id"] in {d["id"] for d in kept}]
        for edit in orphans:
            drop_repeat(edit, exempt.pop(edit["id"]), "; no compose edit that uses it passed")
        dropped_before = list(dropped)
        counts = [(c, len(c.results)) for c, _n in counts]
        normalised[:] = [(i, s, r, None if i in gone else e) for i, s, r, e in normalised]
        log("    checking the rest of the edit set again without it")

    child = ws.harness
    child.edits = [
        {"id": p["id"], "source": p["source"], "what": p["what"], "rationale": p["rationale"]}
        for p in passed
    ]
    info = {"fidelity": fidelity, "test_states": [s[0] for s in states],
            "skill_names": {
                "edits_checked": len(names_checked),
                "edits_rejected": len(names_rejected),
                "rejected": names_rejected,
                "missing_in_parent": names_parent,
                # No edit may add one, so this is never more than the parent's.
                "missing_in_child": skill_names.check_harness(child),
            }}
    if factchecker is not None:
        info["factcheck_extraction"] = {k: v for k, v in factchecker.extraction.items()}
    if rejected is not None:
        info["repeat"] = {"store_entries": len(rejected.entries), "threshold": threshold,
                          "edits_dropped": len(repeats), "repeats": repeats}
        if let_through:  # #25: archive imports a compose edit used as a part
            info["repeat"]["exempt"] = [{"id": i, "kept": i in exempt} for i in let_through]
    if state_checker is not None:
        info["state_change"] = state_checker.info()
    if cite_checker is not None:
        info["cite_check"] = cite_checker.info()
    if compose_checker is not None:
        info["compose"] = compose_checker.info()
    if protected is not None:
        info["protected"] = {"lines": len(protected),
                             "dropped": [d["id"] for d in dropped if d["stage"] == protected_mod.STAGE]}
    if level1_checker is not None:
        info["level1"] = level1_checker.info()
    return child, passed, dropped, info
