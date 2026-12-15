"""Self-tests for issue #20 (Fix C): the precedence paragraph in the Meta
LLM's system prompt (C1), the labelled episode sections, measured facts
before the player's notes (C2), the cite check (C3, behind its flag), and
the leak test extended to the new text.

Data: #16's saved runs (scorer/fixtures17/*.tgz, #17's fixtures: rounds 0-4
of ft09-v4 and vc33-v4 with round 5's report), unpacked into a temporary
directory, so #16's run directories are only read; and a short scripted run
through the loop on ft09 (the known clicks of scorer/tests.py), so the file
lives under scorer/ as #15-#17's tests do. No model is called.

Run with `python -m scorer.tests20` or through `python -m evolve.selftest`.
"""

from __future__ import annotations

import copy
import hashlib
import inspect
import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from typing import Any

import yaml

os.environ.setdefault("OPERATION_MODE", "offline")

from evolve import analyze as analyze_mod  # noqa: E402
from evolve import fix_c, frame_evidence, loop  # noqa: E402
from evolve.action_loop import COLOUR_NAMES, read_records  # noqa: E402
from evolve.harness import load_harness  # noqa: E402
from evolve.propose import meta_messages  # noqa: E402
from evolve.rejected import STORE_FILE  # noqa: E402
from evolve.replay import tool_calls  # noqa: E402
from evolve.stub import ScriptedPlayer  # noqa: E402
from harness.model import ModelResponse, Usage  # noqa: E402
from scorer.tests import NO_SOLUTION, WIN, leaks  # noqa: E402
from scorer.tests16 import ScriptMeta  # noqa: E402
from scorer.tests17 import (GAME_OVER_THEN_WIN, GAMES, SEED5_BLOCK, NotesPlayer, check, clear_problems,  # noqa: E402
                            entry, game_cfg, saved, unpack)

CONFIG = "config_evolve_20.yaml"
ISSUE17_INPUT = os.path.join("results", "issue17", "meta_input_ft09_round5.txt")
FIXED_TEXTS = {"precedence paragraph": fix_c.PRECEDENCE, "measured label": fix_c.MEASURED_LABEL,
               "notes label": fix_c.NOTES_LABEL, "no-evidence line": fix_c.NO_EVIDENCE,
               "section title": fix_c.group_title("v1", False),
               "section title (rejected child)": fix_c.group_title("v1", True)}
GAME_NAMES = re.compile(r"\b(ft09|vc33|ls20)\b", re.IGNORECASE)
COLOUR_NAME = re.compile(r"\b(" + "|".join(sorted({str(n).lower() for n in COLOUR_NAMES.values()})) + r")\b",
                         re.IGNORECASE)


def round_input(game: str, run: str, archive: dict[str, Any], round_index: int, config: str, clear: bool,
                labels: bool) -> tuple[dict[str, Any], list[dict[str, str]], Any]:
    """Round `round_index`'s report and Meta input as the loop builds them,
    from the archive as of the round before. Round 5's "Rejected since
    current parent" is #16's saved one (Fix C does not change it)."""
    rounds = archive["rounds"][:round_index]
    parent_name = rounds[-1]["parent_after"]
    versions = [v for v in archive["versions"] if v["round"] < round_index]
    rejected = [entry(archive, r["child"]) for r in rounds
                if r.get("parent_before") == parent_name and r.get("decision") == "rejected"][-1:]
    parent = load_harness(parent_name, os.path.join(run, "harnesses"))
    report = analyze_mod.analyze(parent, entry(archive, parent_name), versions, rejected, game=game,
                                 clear_block=clear, labels=labels)
    if round_index == 5:
        report["rejected_since_parent"] = saved(run, "analysis.json")["rejected_since_parent"]
    return report, meta_messages(report, parent, game_cfg(game, config)), parent


def text(messages: list[dict[str, str]]) -> str:
    return "=== SYSTEM ===\n" + messages[0]["content"] + "\n\n=== USER ===\n" + messages[1]["content"]


def entries_text(user: str) -> dict[tuple[str, int], str]:
    """Each episode's part of the episode sections, by (version, seed)."""
    pattern = (r"^## (v\d+), seed (\d+)\n(.*?)"
               r"(?=^## v\d+, seed |^EPISODES OF |^REJECTED SINCE CURRENT PARENT|^Propose your edits now)")
    return {(m.group(1), int(m.group(2))): m.group(3).rstrip("\n")
            for m in re.finditer(pattern, user, re.MULTILINE | re.DOTALL)}


def analysis_json(user: str) -> dict[str, Any]:
    start = user.index("'s EPISODES (JSON)\n") + len("'s EPISODES (JSON)\n")
    return json.loads(user[start:user.index("\n\nFRAME EVIDENCE")])


def split_entry(body: str) -> tuple[list[str], str | None]:
    """(the measured lines, the notes or None) of one rendered entry."""
    lines = body.split("\n")
    assert lines[0] == fix_c.MEASURED_LABEL, lines[0]
    if fix_c.NOTES_LABEL not in lines:
        return lines[1:], None
    at = lines.index(fix_c.NOTES_LABEL)
    return lines[1:at], "\n".join(lines[at + 1:])


def records_of(report_entry: dict[str, Any], seed: int) -> list[dict[str, Any]]:
    item = next(e for e in report_entry["episodes"] if e["seed"] == seed)
    return tool_calls(read_records(item["trajectory"]))


# ---------------------------------------------------------------------------
# C1: the precedence paragraph
# ---------------------------------------------------------------------------


def precedence_checks(runs: dict[str, Any]) -> None:
    print("C1: the precedence paragraph in the Meta LLM's system prompt")
    with open(fix_c.PROMPT_FILE, encoding="utf-8") as handle:
        stored = handle.read()
    check(fix_c.PRECEDENCE == stored.strip() and fix_c.PRECEDENCE.startswith("The input has two kinds")
          and fix_c.PRECEDENCE.endswith("unless the measured facts support it."),
          "the paragraph is evolve/prompts/precedence.md, read verbatim (the issue's text)")
    run, archive = runs["ft09"]
    _report, messages, _parent = round_input("ft09", run, archive, 5, CONFIG, True, True)
    _report17, messages17, _parent = round_input("ft09", run, archive, 5, "config_evolve_17.yaml", True, False)
    system = messages[0]["content"]
    check(system.count(fix_c.PRECEDENCE) == 1 and fix_c.PRECEDENCE not in messages[1]["content"],
          "#16's round 5 with Fix C: the paragraph is in the system prompt exactly once, not in the user message")
    check(system == messages17[0]["content"] + "\n" + fix_c.PRECEDENCE + "\n",
          "the system prompt is #17's with the paragraph appended, nothing else changed")
    _report4, messages4, _parent = round_input("ft09", run, archive, 4, CONFIG, True, True)
    check(messages4[0]["content"] == system, "round 4 (another parent, a rejected child): the same system prompt, "
                                             "byte for byte")
    check(fix_c.CITE_TEXT not in system and not fix_c.flags(game_cfg("ft09", CONFIG))["cite_check"],
          "C3 is off in config_evolve_20.yaml, and the Meta prompt does not mention it")


# ---------------------------------------------------------------------------
# C2: the episode sections, on #16's saved data
# ---------------------------------------------------------------------------


def labels_checks(runs: dict[str, Any]) -> None:
    print("C2: measured facts, then the player's notes, per episode (#16's round 5, no new play)")
    run, archive = runs["ft09"]
    report, messages, parent = round_input("ft09", run, archive, 5, CONFIG, True, True)
    user = messages[1]["content"]
    groups = report["episode_sections"]["groups"]
    check([(g["version"], g["rejected"], len(g["entries"])) for g in groups] == [("v4", False, 5)],
          "one section, v4's five episodes (round 5 has no rejected child)")
    check(user.index("FRAME EVIDENCE for v4") < user.index("EPISODES OF v4: ")
          < user.index("REJECTED SINCE CURRENT PARENT"),
          "the section comes after the frame evidence and before \"Rejected since current parent\"")
    bodies = entries_text(user)
    check(sorted(bodies) == [("v4", s) for s in range(1, 6)], f"an entry per episode: {sorted(bodies)}")
    # #17's input as config_evolve_17.yaml builds it; that it is #17's saved
    # file is checked below (by its SHA-1: results/ is not uploaded to TC1).
    report17, messages17, _parent = round_input("ft09", run, archive, 5, "config_evolve_17.yaml", True, False)
    issue17 = text(messages17)
    notes17 = {e["seed"]: e["final_notes"] for e in analysis_json(messages17[1]["content"])["episodes"]}
    v4 = entry(archive, "v4")
    for seed in range(1, 6):
        measured, notes = split_entry(bodies[("v4", seed)])
        body = bodies[("v4", seed)]
        check(body.startswith(fix_c.MEASURED_LABEL + "\n") and notes is not None
              and body.index(fix_c.MEASURED_LABEL) < body.index(fix_c.NOTES_LABEL),
              f"seed {seed}: the measured facts come before the notes, both labelled")
        check(notes == fix_c.final_notes(records_of(v4, seed)) == notes17[seed],
              f"seed {seed}: the notes are verbatim: the trajectory's final notes, as #17's input showed them")
        lines, steps = frame_evidence.episode_lines(report["frame_evidence"], seed)
        frame_text = report["frame_evidence"]["text"].split("\n")
        if seed == 5:
            check(measured == SEED5_BLOCK + lines,
                  "seed 5: the Fix B block opens the measured facts, then the seed's frame evidence")
        else:
            check(measured == lines and lines and all(line in frame_text for line in lines)
                  and "How the clear happened" not in body,
                  f"seed {seed} (no clear): the measured facts are its frame-evidence lines ({len(lines)}, as in "
                  f"FRAME EVIDENCE), no Fix B block")
        check(steps == next(e for e in report["frame_evidence"]["episodes"] if e["seed"] == seed)["steps"],
              f"seed {seed}: its step count is kept for the cite check ({steps})")
    data = analysis_json(user)
    check(not any(k in e for e in data["episodes"] for k in ("final_notes", "how_the_clear_happened"))
          and "\"final_notes\"" not in user and "\"how_the_clear_happened\"" not in user,
          "the notes and the block are no longer in the analysis JSON")
    check(user.count(fix_c.MEASURED_LABEL) == 5 and user.count(fix_c.NOTES_LABEL) == 5,
          "each label appears once per episode")

    print("C2: nothing else in the input changes")
    from analysis.issue20_replay import BUILD

    digest = hashlib.sha1(issue17.encode("utf-8")).hexdigest()
    on_disk = None
    if os.path.exists(ISSUE17_INPUT):  # here, not on TC1
        with open(ISSUE17_INPUT, encoding="utf-8") as handle:
            on_disk = handle.read()
    check(digest == BUILD["B"][3] and on_disk in (None, issue17),
          f"config_evolve_17.yaml still builds #17's saved input byte for byte (SHA-1 {digest[:12]}; "
          f"{ISSUE17_INPUT} {'compared too' if on_disk is not None else 'not here'})")
    stripped = copy.deepcopy(report17)
    for digest in stripped["episodes"] + [e for c in stripped["recent_rejected_children"] for e in c["episodes"]]:
        digest.pop("final_notes", None)
        digest.pop("how_the_clear_happened", None)
    user17 = meta_messages(stripped, parent, game_cfg("ft09", "config_evolve_17.yaml"))[1]["content"]
    check(user.replace(report["episode_sections"]["text"] + "\n\n", "", 1) == user17,
          "the user message is #17's minus the notes and the block in the JSON, plus the episode sections")
    check("episode_sections" not in report17, "without fix_c.labels Analyze adds no episode sections")

    print("C2: a rejected child's episodes (#16's round 4: parent v1, child v3 cleared seed 4)")
    report4, messages4, _parent = round_input("ft09", run, archive, 4, CONFIG, True, True)
    user4 = messages4[1]["content"]
    groups4 = report4["episode_sections"]["groups"]
    check([(g["version"], g["rejected"]) for g in groups4] == [("v1", False), ("v3", True)]
          and fix_c.group_title("v3", True) in user4 and user4.index("EPISODES OF v1: ") < user4.index("EPISODES OF v3"),
          "two sections: the parent v1's episodes, then v3's, titled as rejected at the Gate")
    child = analyze_mod.load_episodes(entry(archive, "v3"))
    blocks = analyze_mod.clear_blocks(entry(archive, "v3"), child, [tuple(b) for b in report4["clear_blocks"]["bars"]])
    evidence = analyze_mod._child_evidence(child, blocks)
    bodies4 = entries_text(user4)
    for seed in range(1, 6):
        measured, notes = split_entry(bodies4[("v3", seed)])
        lines, _steps = frame_evidence.episode_lines(evidence, seed)
        episode = next(e for e in child if e["seed"] == seed)
        made = blocks.get(episode["episode"])
        check(measured == (made["lines"] if made else []) + lines and lines
              and notes == (fix_c.final_notes(tool_calls(episode["records"])) or None),
              f"v3 seed {seed}: {'its Fix B block, then ' if made else ''}its own frame-evidence lines, then its "
              f"notes verbatim")
    made = next(b for b in report4["clear_blocks"]["blocks"] if b["version"] == "v3")
    seed = made["seed"]
    empty = {"excerpts": {"best_episode": [], "worst_episode": []},
             "clear_blocks": {"excerpt_episodes": {"best_episode": None, "worst_episode": None}}}
    episode = next(e for e in child if e["seed"] == seed)
    found = clear_problems(bodies4[("v3", seed)], empty, {"seed": seed, **episode}, made["facts"])
    check(seed == 4 and found == [] and f"level cleared at step {made['facts']['clear_step']}" in bodies4[("v3", 4)],
          f"v3 seed 4's entry shows the clear only as \"level cleared at step N\", no board of the attempt that "
          f"cleared {found or ''}")
    child_json = analysis_json(user4)["recent_rejected_children"][0]["episodes"]
    check(not any("final_notes" in e for e in child_json), "the child's digests in the JSON carry no notes either")

    print("C2: determinism")
    again, messages_again, _parent = round_input("ft09", run, archive, 5, CONFIG, True, True)
    again4, messages4_again, _parent = round_input("ft09", run, archive, 4, CONFIG, True, True)
    check(text(messages_again) == text(messages) and text(messages4_again) == text(messages4),
          "building round 5's and round 4's inputs twice gives identical bytes")


# ---------------------------------------------------------------------------
# Leak test, extended
# ---------------------------------------------------------------------------


def leak_checks(runs: dict[str, Any]) -> None:
    print("leak test: the new text and the Fix C input (#20)")
    for name, value in FIXED_TEXTS.items():
        problems = [p for g in GAMES for p in leaks(g, value)]
        for pattern, what in ((GAME_NAMES, "a game name"), (COLOUR_NAME, "a colour"), (re.compile(r"\d"), "a digit"),
                              (re.compile(r"\bbar\b", re.IGNORECASE), "the bar")):
            hit = pattern.search(value.replace("v1", ""))
            if hit:
                problems.append(f"{what}: {hit.group(0)!r}")
        check(problems == [], f"{name}: no game knowledge {problems or ''}")
    problems = [p for g in GAMES for p in leaks(g, fix_c.CITE_TEXT)]
    check(problems == [] and not COLOUR_NAME.search(fix_c.CITE_TEXT) and not GAME_NAMES.search(fix_c.CITE_TEXT),
          f"C3's prompt line: no game knowledge {problems or ''}")
    code = inspect.getsource(fix_c)
    check(all(leaks(g, code) == [] for g in GAMES) and not GAME_NAMES.search(code),
          "evolve/fix_c.py: no game notes, no game name")
    for game in GAMES:
        run, archive = runs[game]
        report, messages, _parent = round_input(game, run, archive, 5, CONFIG, True, True)
        full = "\n\n".join(m["content"] for m in messages)
        problems = {}
        for made in report["clear_blocks"]["blocks"]:
            item = next(e for e in entry(archive, made["version"])["episodes"] if e["seed"] == made["seed"])
            episode = {"seed": made["seed"], "episode": item["episode"], "records": read_records(item["trajectory"]),
                       "frames": item["frames"], "solved": True}
            problems[made["seed"]] = clear_problems(full, report, episode, made["facts"])
        check(problems and all(p == [] for p in problems.values()),
              f"{game} round 5: Fix B's leak test still holds with the block moved (seeds {sorted(problems)} "
              f"cleared) {[p for p in problems.values() if p] or ''}")
        # Every line of the sections is a fixed string, a block line, a line
        # of the frame evidence, or the player's own notes: nothing added.
        allowed = set(report["frame_evidence"]["text"].split("\n")) | set(FIXED_TEXTS.values()) | {""}
        allowed |= {line for b in report["clear_blocks"]["blocks"] for line in b["lines"]}
        notes = {line for g in report["episode_sections"]["groups"] for e in g["entries"]
                 for line in e["notes"].split("\n")}
        other = [line for line in report["episode_sections"]["text"].split("\n")
                 if line not in allowed | notes and not re.fullmatch(r"## v\d+, seed \d+", line)
                 and line != fix_c.group_title(report["version"], False)]
        check(other == [], f"{game}: the sections add nothing but fixed strings, blocks, frame-evidence lines and "
                           f"notes {other[:2] or ''}")


# ---------------------------------------------------------------------------
# Through the loop: no notes, the paragraph every round, the cite check (C3)
# ---------------------------------------------------------------------------


@dataclass
class RuleExtractor:
    """Fact-check extractor stand-in: a "RULE:" line is one claim of kind
    "other" (a game rule the game cannot check: unverifiable, kept)."""

    model: str = "rule-extractor"
    usage: Usage = field(default_factory=Usage)

    def complete(self, messages, max_tokens=None) -> ModelResponse:
        body = messages[-1]["content"]
        claims = []
        for match in re.finditer(r"^=== edit (\S+):", body, re.MULTILINE):
            rest = body[match.end():]
            rest = rest[:rest.find("=== edit")] if "=== edit" in rest else rest
            claims += [{"edit": match.group(1), "quote": line.strip(), "kind": "other"}
                       for line in rest.splitlines() if "RULE:" in line]
        return ModelResponse(text=json.dumps({"claims": claims}), tokens_in=10, tokens_out=10, latency_ms=1)


@dataclass
class QuotingMeta(ScriptMeta):
    """ScriptMeta whose round-2 edits quote a measured line of its input."""

    def complete(self, messages, max_tokens=None) -> ModelResponse:
        if len(self.seen) == 1:
            user = messages[-1]["content"]
            after = user.split(fix_c.MEASURED_LABEL + "\n", 1)[1]
            line = after.split("\n", 1)[0]
            self.script[1][0]["rationale"] = f'the measured facts say "{line.strip()}"'
        return super().complete(messages, max_tokens)


CITE_SCRIPT = [
    [{"op": "add", "target": "prompt", "name": "rule_a", "rationale": "the player's notes say so",
      "content": "RULE A\n- RULE: the level ends after a fixed number of clicks."},
     {"op": "add", "target": "prompt", "name": "rule_b", "rationale": "seed 3 step 2 changed the screen",
      "content": "RULE B\n- RULE: some clicks change cells on the screen."},
     {"op": "add", "target": "prompt", "name": "rule_c", "rationale": "see seed 3 step 999",
      "content": "RULE C\n- RULE: a restart follows a game over."},
     {"op": "add", "target": "prompt", "name": "tips", "rationale": "r",
      "content": "TIPS\n- Note which cells each click changes."}],
    [{"op": "add", "target": "prompt", "name": "rule_d", "rationale": "(set by QuotingMeta)",
      "content": "RULE D\n- RULE: every click lands on a cell."},
     {"op": "add", "target": "prompt", "name": "rule_e",
      "rationale": "the frame evidence says \"this line is nowhere in the measured facts\"",
      "content": "RULE E\n- RULE: the screen is a square grid."}],
]


def loop_checks() -> None:
    print("through the loop (ft09, scripted, 2 rounds, C3 on): no notes, the paragraph every round, the cite check")
    cfg = game_cfg("ft09", CONFIG)
    cfg["budget"] |= {"max_actions": 40, "max_turns": 10}
    cfg["fix_c"]["cite_check"] = True
    root = tempfile.mkdtemp(prefix="loop20_")
    players = {1: lambda: NotesPlayer(list(GAME_OVER_THEN_WIN["ft09"])), 2: lambda: ScriptedPlayer(list(WIN["ft09"])),
               3: lambda: NotesPlayer(list(NO_SOLUTION["ft09"])), 4: lambda: ScriptedPlayer(list(NO_SOLUTION["ft09"]))}
    seen: list[list[dict[str, str]]] = []
    archive = loop.run(cfg, loop.Paths(root, title="self-test"), 2,
                       lambda seed: players.get(seed, players[3])(),
                       lambda: QuotingMeta(copy.deepcopy(CITE_SCRIPT), seen), log=lambda _m: None,
                       fact_factory=RuleExtractor)
    systems = [m[0]["content"] for m in seen]
    check(len(seen) >= 2 and all(s == systems[0] for s in systems) and systems[0].count(fix_c.PRECEDENCE) == 1
          and not any(fix_c.PRECEDENCE in m[1]["content"] for m in seen),
          f"{len(seen)} Meta calls over 2 rounds: the paragraph once in each system prompt, byte-identical, never in "
          f"the user message")
    check(fix_c.CITE_TEXT in systems[0], "C3 on: the Meta prompt's VALIDATION list says how to cite")
    bodies = entries_text(seen[0][1]["content"])
    no_notes = sorted(s for (v, s), body in bodies.items() if v == "v0" and fix_c.NOTES_LABEL not in body)
    check(no_notes == [2, 4] and all(split_entry(bodies[("v0", s)])[0] for s in (2, 4)),
          f"round 1: the episodes whose player wrote no notes (seeds {no_notes}) have the measured facts only, no "
          f"empty notes header")
    one = split_entry(bodies[("v0", 1)])
    check(one[0][0].startswith("How the clear happened (seed 1") and any("Warning" in line for line in one[0])
          and one[1] and one[1].startswith("turn "),
          "round 1, seed 1 (clear after a game over): the block and its warning in the measured facts, then the "
          "notes")
    check(all(leaks("ft09", "\n\n".join(m["content"] for m in call)) == [] for call in seen),
          "the leak scanner finds nothing in any of the run's Meta inputs")

    first = json.load(open(os.path.join(root, "reports", "round_1", "validation.json"), encoding="utf-8"))
    attempt = first["attempts"][0]
    passed = {p["edit"]["name"]: p for p in attempt["passed"]}
    dropped = {d["edit"]["name"]: d for d in attempt["dropped"] if isinstance(d.get("edit"), dict)}
    check(dropped.get("rule_a", {}).get("stage") == "cite-check"
          and dropped["rule_a"]["reason"].startswith("uncited_claim"),
          f"a rule with no citation is dropped: {dropped.get('rule_a', {}).get('reason')}")
    check(passed.get("rule_b", {}).get("cite_check", {}).get("verdict") == "cited",
          "a rule citing a real step (seed 3 step 2) passes")
    check(dropped.get("rule_c", {}).get("stage") == "cite-check" and "seed 3 step 999" in dropped["rule_c"]["reason"],
          f"a rule citing a step that does not exist is dropped: {dropped.get('rule_c', {}).get('reason')}")
    check(passed.get("tips", {}).get("cite_check", {}).get("verdict") == "n/a",
          "an edit that states no goal or rule needs no citation")
    check(attempt["info"]["cite_check"]["uncited"] == 2 and attempt["info"]["cite_check"]["cited"] == 1,
          f"validation.json counts the cite check: {attempt['info']['cite_check']}")
    clears = {b["seed"]: b["facts"]["clear_step"] for b in json.load(open(os.path.join(
        root, "reports", "round_1", "analysis.json"), encoding="utf-8"))["clear_blocks"]["blocks"]}
    check(clears == {1: 36, 2: 4} and attempt["info"]["cite_check"]["seeds"]["2"] == 4,
          "a cleared episode's steps run to its clearing step (part A leaves that step out, the block names it)")
    second = json.load(open(os.path.join(root, "reports", "round_2", "validation.json"), encoding="utf-8"))
    attempt2 = second["attempts"][0]
    by_name = {**{p["edit"]["name"]: ("passed", p) for p in attempt2["passed"]},
               **{d["edit"]["name"]: ("dropped", d) for d in attempt2["dropped"] if isinstance(d.get("edit"), dict)}}
    check(by_name.get("rule_d", ("", {}))[0] == "passed" and by_name["rule_d"][1]["cite_check"]["verdict"] == "cited",
          f"round 2: a rule quoting a measured line exactly passes ({by_name.get('rule_d', ('', {}))[1].get('rationale')})")
    check(by_name.get("rule_e", ("", {}))[0] == "dropped" and by_name["rule_e"][1]["stage"] == "cite-check",
          "round 2: a rule quoting a line that is not in the measured facts is dropped")
    store = [json.loads(line) for line in open(os.path.join(root, STORE_FILE), encoding="utf-8")]
    uncited = sorted(e["name"] for e in store if e.get("reason") == "uncited_claim")
    check(uncited == ["rule_a", "rule_c", "rule_e"]
          and all(e["rejected_by"] == "validate: cite-check" for e in store if e.get("reason") == "uncited_claim"),
          f"rejected_edits.jsonl logs them with the reason uncited_claim: {uncited}")

    saved_report = json.load(open(os.path.join(root, "reports", "round_1", "analysis.json"), encoding="utf-8"))
    v0 = load_harness("v0", os.path.join(root, "harnesses"))
    rebuilt = analyze_mod.analyze(v0, entry(archive, "v0"), [v for v in archive["versions"] if v["round"] < 1], [],
                                  game="ft09", clear_block=True, labels=True)
    check(rebuilt["episode_sections"] == saved_report["episode_sections"],
          "rebuilding round 1's report from the run gives the same episode sections")
    from evolve import smoke

    results: list[tuple[str, Any, str]] = []
    smoke._issue20_checks(cfg, root, loop.Paths(root), archive, lambda *item: results.append(item))
    check(len(results) == 1 and results[0][1] is True and os.path.exists(os.path.join(root, "smoke_meta_input.txt")),
          f"the smoke job's Fix C check passes on this run: {results[0][2] if results else 'not run'}")


def citation_checks() -> None:
    print("C3: what counts as a citation (only that it exists is checked)")
    report = {"episode_sections": {"groups": [{"version": "v1", "rejected": False, "entries": [
                  {"version": "v1", "episode": 1, "seed": 5, "steps": 37, "notes": "",
                   "measured": ["- seed 5: 37 steps: 36 clicks on 16 distinct cells; level cleared at step 37"]}]}]},
              "frame_evidence": {"text": "B. ON-SCREEN CHANGES\n- regular: rows 63-63, cols 0-63 changed on 742 steps"}}
    checker = fix_c.CiteChecker(report)
    facts = {"verdict": "unverifiable", "claims": [{"kind": "goal_requirement"}], "summary": "1 claims"}

    def verdict(rationale: str, source: str = "meta", claims: dict[str, Any] = facts) -> str:
        return checker.check({"source": source, "rationale": rationale}, claims)["verdict"]

    check(verdict("seed 5 step 37") == verdict("Seed 5, step 1") == "cited" and verdict("seed 5 step 38") == "uncited"
          and verdict("seed 4 step 3") == "uncited", "a step exists only within that seed's steps (1-37)")
    check(verdict('as "rows 63-63, cols 0-63 changed on 742 steps" shows') == "cited"
          and verdict("`36 clicks on 16 distinct cells`") == "cited"
          and verdict("“regular: rows 63-63, cols 0-63”") == "cited",
          "a quoted line of the frame evidence or of a measured section counts (straight, backtick or curly quotes)")
    check(verdict('"cols 0-63"') == "uncited" and verdict('"rows 63-63, cols 0-63 changed on 743 steps"') == "uncited",
          "a quote shorter than 20 characters, or not in the measured facts word for word, does not")
    check(verdict("", source="rule") == "n/a"
          and verdict("", claims={"verdict": "true", "claims": [{"kind": "location"}], "summary": "1 claims"}) == "n/a"
          and verdict("", claims={"verdict": "unverifiable", "claims": [],
                                  "summary": "claims could not be extracted (x)"}) == "not checked",
          "rule-based edits, edits with no goal or rule claim and edits whose claims could not be read are not "
          "dropped")


@dataclass
class ReplayStub:
    """The replay test's model stand-in: the Meta LLM answers with #16's real
    round-5 reply; the fact-check extractor finds one goal claim per output."""

    reply: str
    model: str = "replay-stub"
    usage: Usage = field(default_factory=Usage)

    def complete(self, messages, max_tokens=None) -> ModelResponse:
        if messages[0]["content"].startswith("You extract checkable factual claims"):
            text = json.dumps({"claims": [{"edit": "e2", "quote": "Goal: Fill the progress bar to 64/64 lime cells",
                                           "kind": "goal_requirement", "requires": ["other"]}]})
        else:
            text = self.reply
        return ModelResponse(text=text, tokens_in=10, tokens_out=10, latency_ms=1)


def replay_checks(runs: dict[str, Any]) -> None:
    print("offline replay test: the scorer-side labels, on #16's real round-5 Meta output")
    from analysis import issue20_replay as replay

    run, _archive = runs["ft09"]
    meta = saved(run, "attempts.json")[0]["meta"]
    flags = replay.sentence_flags(meta["analysis"], meta["edits"])
    over = [s["sentence"] for s in flags["sentences"]["unsupported_game_over"]]
    check(flags["bar_only_goal"] and [s["sentence"] for s in flags["sentences"]["bar_goal"]]
          == ["- Goal: Fill the progress bar to 64/64 lime cells (32 effective clicks needed)."],
          "#16's output makes \"fill the bar\" the only goal (its goal line), as the issue says")
    check(flags["unsupported_game_over_rule"] and any("all 8 outer blocks have the same color" in s for s in over)
          and any("'game over' state triggered by a specific block configuration" in s for s in over),
          f"#16's output states a game-over rule the frames do not support ({len(over)} sentences, e.g. \"all 8 "
          f"outer blocks have the same color as the center\")")
    good = replay.sentence_flags(
        "The goal-progress score is stuck at 0.75. The goal is to make the tiles match the pattern. Game over came "
        "when the bar was full (64/64). It stops if the level is cleared or game over occurs.",
        [{"op": "add", "target": "prompt", "name": "x", "rationale": "seed 5 step 33",
          "content": "- Game over happens when the bar fills.\n- Goal: fill the bar."}])
    check(not good["bar_only_goal"] and not good["unsupported_game_over_rule"],
          "not counted: a goal-progress score, a bar goal next to a pattern goal, a game over when the bar is "
          "full, a game over as a condition only")
    out = tempfile.mkdtemp(prefix="replay20_")
    code = replay.main(["--n", "1", "--workers", "2", "--out", out], client_factory=lambda _cfg: ReplayStub(meta["reply"]))
    table = json.load(open(os.path.join(out, "table.json"), encoding="utf-8"))
    saved_output = json.load(open(os.path.join(out, "C_01.json"), encoding="utf-8"))
    check(code == 0 and all(r["outputs"] == 1 and r["bar_only_goal"] == 1 and r["unsupported_game_over_rule"] == 1
                            and r["all_claims_match"] == 0 for r in table["rows"].values())
          and saved_output["labels"]["claims"][0]["label"] == "unverifiable"
          and os.path.exists(os.path.join(out, "table.md")),
          "the replay script end to end (stub model, 1 output per condition): outputs saved, claims labelled by "
          "the fact-check, the 3 x 3 table written")
    again = replay.main(["--n", "1", "--out", out], client_factory=lambda _cfg: None)
    check(again == 0, "a rerun requests nothing already saved or labelled (resumable)")


def config_checks() -> None:
    print("config_evolve_20.yaml: #17's, plus Fix C and the model #17's run used")
    with open("config_evolve_17.yaml", encoding="utf-8") as handle:
        c17 = yaml.safe_load(handle)
    with open(CONFIG, encoding="utf-8") as handle:
        c20 = yaml.safe_load(handle)
    check(c20["fix_c"] == {"precedence": True, "labels": True, "cite_check": False}
          and not any(any(fix_c.flags(game_cfg("ft09", c)).values())
                      for c in ("config_evolve_16.yaml", "config_evolve_17.yaml")),
          "fix_c: C1 and C2 on, C3 off; #16's and #17's configs have no fix_c")
    check(all(c20[r]["model"] == "Qwen/Qwen3.8-27B-FP8" and c20[r]["fallback_model"] is None for r in ("player", "meta")),
          "player and Meta LLM: Qwen3.8-27B (what #17's run used), no fallback")
    for c in (c17, c20):
        c.pop("experiment")
        c.pop("fix_c", None)
        for role in ("player", "meta"):
            c[role].pop("model")
            c[role].pop("fallback_model")
    check(c17 == c20, "everything else is #17's (budgets, seeds, gate, rules, Fix B, checks, checkpoint)")


def main() -> None:
    runs = {game: unpack(game) for game in GAMES}
    config_checks()
    precedence_checks(runs)
    labels_checks(runs)
    leak_checks(runs)
    citation_checks()
    replay_checks(runs)
    loop_checks()


if __name__ == "__main__":
    main()
    print("all #20 self-tests passed")
