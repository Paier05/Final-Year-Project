"""Self-tests for issue #22 (Fix D): D1's measured lines under each regular
region of the frame evidence and D1c's sentence, D2a's "unverified" header
over the harness text not in v0, D2b's claims-review paragraph, D2c's check
and its one retry (stale_claim_kept, no_claims_review), --start-harness, the
smoke check, and the leak test extended to the new text.

Data: #20's saved run (scorer/fixtures22/ft09-v6c.tgz: rounds 0-5 of
runs/ft09-v6c and round 3's report) and #16's (scorer/fixtures17, #17's
fixtures), each unpacked into a temporary directory, so the run directories
are only read; synthetic trajectories for the cases no run has; and a short
scripted run through the loop on ft09. No model is called.

Run with `python -m scorer.tests22` or through `python -m evolve.selftest`.
"""

from __future__ import annotations

import copy
import inspect
import json
import os
import re
import tarfile
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import yaml

os.environ.setdefault("OPERATION_MODE", "offline")

from evolve import analyze as analyze_mod  # noqa: E402
from evolve import clear_block, fix_c, fix_d, frame_evidence, loop  # noqa: E402
from evolve.action_loop import load_frames, read_records  # noqa: E402
from evolve.harness import load_harness  # noqa: E402
from evolve.propose import clear_block_on, meta_edits, meta_messages  # noqa: E402
from evolve.rejected import STORE_FILE  # noqa: E402
from evolve.replay import tool_calls  # noqa: E402
from evolve.stub import ScriptedPlayer  # noqa: E402
from harness.model import ModelResponse, Usage  # noqa: E402
from scorer.tests import NO_SOLUTION, WIN, leaks  # noqa: E402
from scorer.tests17 import GAME_OVER_THEN_WIN, GAMES, check, entry, game_cfg, saved, unpack  # noqa: E402
from scorer.tests20 import COLOUR_NAME, GAME_NAMES, text  # noqa: E402

CONFIG = "config_evolve_22.yaml"
CONFIG20 = "config_evolve_20.yaml"
FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures22", "ft09-v6c.tgz")
CONFIG20_ROUND3_PARENT = "v2"   # #20's round 3: the input the replay test's second condition uses
CLAIM = "The goal is to fill the progress bar on row 63"   # #20's v2-v5 strategy prompt
ROLE_WORDS = re.compile(r"\b(bar|budget|progress|timer|counter|lives|goal|score|hud)\b", re.IGNORECASE)
FIXED_TEXTS = {"D1c sentence": fix_d.REGION_SENTENCE, "D2b paragraph": fix_d.REVIEW,
               "D2a header": fix_d.UNVERIFIED_HEADER, "D2a pointer": fix_d.MOVED_TEXT,
               "reply-format line": fix_d.FORMAT_LINE.format(),
               "D2c retry message": fix_d.retry_text([{"claim": "x", "decision": "delete"}])}
D1_LINE = re.compile(
    r"^    - (does not depend on the action: changed by \d+ cells? after every screen-changing (click|action) "
    r"\(\d+ of \d+[^)]*\).*"
    r"|depends on the action: changed after \d+ of the \d+ screen-changing (click|action)s; by action: .+"
    r"|the amount varied, the same way after every action and on every clicked cell: .+"
    r"|no game action changed the screen.*"
    r"|on restarts: after .+ x\d+: .+"
    r"|(at each of the \d+ game overs|at the \d+ game overs?): .+ differ from the start.*"
    r"|no game over in these episodes.*"
    r"|at (the clear|the \d+ clears) \(seeds? [\d, ]+\): .+ differ from the start, on the frame before the clearing "
    r"action)$"
    r"|^      by clicked cell: .+$")


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------


def unpack20() -> tuple[str, dict[str, Any]]:
    """#20's ft09 run in a temporary directory, the archive's paths pointing there."""
    root = tempfile.mkdtemp(prefix="fix22_ft09_")
    with tarfile.open(FIXTURE) as tar:
        tar.extractall(root, filter="data")
    run = os.path.join(root, "runs", "ft09-v6c").replace(os.sep, "/")
    with open(os.path.join(run, "archive.json"), encoding="utf-8") as handle:
        archive = json.load(handle)
    for version in archive["versions"]:
        for episode in version["episodes"]:
            for key in ("trajectory", "frames"):
                episode[key] = episode[key].replace("runs/ft09-v6c/", run + "/")
    return run, archive


def section_of(run: str, round_index: int) -> dict[str, Any]:
    with open(os.path.join(run, "reports", f"round_{round_index}", "analysis.json"), encoding="utf-8") as handle:
        return json.load(handle)["rejected_since_parent"]


def build_input(game: str, run: str, archive: dict[str, Any], round_index: int, config: str | dict[str, Any],
                section: dict[str, Any] | None) -> tuple[dict[str, Any], list[dict[str, str]], Any]:
    """Round `round_index`'s report and Meta input as the loop builds them
    with `config`'s flags, from the archive as of the round before; the
    "Rejected since current parent" section is the saved one."""
    cfg = game_cfg(game, config) if isinstance(config, str) else config
    rounds = archive["rounds"][:round_index]
    parent_name = rounds[-1]["parent_after"]
    versions = [v for v in archive["versions"] if v["round"] < round_index]
    rejected = [entry(archive, r["child"]) for r in rounds
                if r.get("parent_before") == parent_name and r.get("decision") == "rejected"][-1:]
    parent = load_harness(parent_name, os.path.join(run, "harnesses"))
    flags = fix_d.flags(cfg)
    report = analyze_mod.analyze(parent, entry(archive, parent_name), versions, rejected, game=game,
                                 clear_block=clear_block_on(cfg), labels=fix_c.flags(cfg)["labels"],
                                 region_dependence=flags["region_dependence"],
                                 region_sentence=flags["region_sentence"])
    if section is not None:
        report["rejected_since_parent"] = section
    return report, meta_messages(report, parent, cfg), parent


def inputs(runs: dict[str, Any], config: str | dict[str, Any]) -> dict[str, tuple[dict[str, Any], list, Any]]:
    """The three Meta inputs the tests use: #20's round 3, #16's round 5 of
    both games."""
    run20, archive20 = runs["ft09-v6c"]
    out = {"ft09-v6c round 3": build_input("ft09", run20, archive20, 3, config, section_of(run20, 3))}
    for game in GAMES:
        run, archive = runs[game]
        out[f"{game}-v4 round 5"] = build_input(game, run, archive, 5, config, saved(run, "analysis.json")
                                                ["rejected_since_parent"])
    return out


def episodes_of(version_entry: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"seed": e["seed"], "records": read_records(e["trajectory"]), "frames": load_frames(e["frames"])}
            for e in version_entry["episodes"]]


def d1_lines(report: dict[str, Any]) -> list[str]:
    return [line for d in report["frame_evidence"].get("region_dependence") or []
            for line in frame_evidence.dependence_lines(d)]


# ---------------------------------------------------------------------------
# Config and "nothing else changes"
# ---------------------------------------------------------------------------


def config_checks() -> None:
    print("config_evolve_22.yaml: #20's, plus Fix D")
    with open(CONFIG20, encoding="utf-8") as handle:
        c20 = yaml.safe_load(handle)
    with open(CONFIG, encoding="utf-8") as handle:
        c22 = yaml.safe_load(handle)
    check(c22["fix_d"] == {k: True for k in fix_d.FLAGS} and not any(fix_d.flags(c20).values()),
          "fix_d: D1, D1c, D2a and D2b/D2c on; #20's config has no fix_d")
    check(c22["fix_c"] == {"precedence": True, "labels": True, "cite_check": False}
          and c22["analyze"]["clear_block"] is True,
          "Fix B on, Fix C with C1 and C2 on, C3 off (as #20)")
    for c in (c20, c22):
        c.pop("experiment")
        c.pop("fix_d", None)
    check(c20 == c22, "everything else is #20's (model, budgets, seeds, gate, rules, checks, checkpoint)")


def unchanged_checks(runs: dict[str, Any]) -> dict[str, Any]:
    print("Fix D off: #20's inputs, byte for byte; #20's round 3 rebuilt as #20 built it")
    off = game_cfg("ft09", CONFIG)
    off["fix_d"] = {k: False for k in fix_d.FLAGS}
    built20 = inputs(runs, CONFIG20)
    for name, (report, messages, _parent) in inputs(runs, off).items():
        cfg20 = built20[name]
        check(text(messages) == text(cfg20[1]), f"{name}: config 22 with fix_d off gives #20's Meta input")
    run, _archive = runs["ft09-v6c"]
    report, messages, parent = built20["ft09-v6c round 3"]
    with open(os.path.join(run, "reports", "round_3", "analysis.json"), encoding="utf-8") as handle:
        stored = json.load(handle)
    with open(os.path.join(run, "reports", "round_3", "attempts.json"), encoding="utf-8") as handle:
        sent = json.load(handle)[0]["meta"]["prompt_chars"]

    def strip(r: dict[str, Any]) -> dict[str, Any]:
        r = copy.deepcopy(r)
        r["frame_evidence"].pop("per_step_files", None)
        return r

    chars = sum(len(m["content"]) for m in messages)
    check(parent.version == "v2" and strip(report) == strip(stored) and chars == sent,
          f"#20's round 3 (parent v2) rebuilt from the fixture with config 20: the report equals the saved "
          f"analysis.json, the Meta input is {chars} chars as #20 sent ({sent}): replay condition C of input 2")
    return built20


# ---------------------------------------------------------------------------
# D1
# ---------------------------------------------------------------------------


def d1_run20_checks(runs: dict[str, Any]) -> None:
    print("D1 on #20's run (rounds 2-5): the row-63 region, the same amount whatever cell, fills as Fix B counts")
    run, archive = runs["ft09-v6c"]
    for version in ("v2", "v3", "v4", "v5"):
        item = entry(archive, version)
        episodes = episodes_of(item)
        evidence = frame_evidence.build(episodes, dependence=True, sentence=fix_d.REGION_SENTENCE)
        regular = [r for r in evidence["regions"] if r["kind"] == "regular"]
        dependence = evidence["region_dependence"]
        lines = [line for d in dependence for line in frame_evidence.dependence_lines(d)]
        # Fix B's way, independently: its bar from the run's episodes so far,
        # its fill count on the frames of every game over and restart.
        bars = clear_block.bar_regions([{"records": e["records"], "frames": e["frames"]}
                                        for v in archive["versions"] if v["round"] <= item["round"]
                                        for e in episodes_of(v)])
        overs, after = Counter(), Counter()
        for episode in episodes:
            first = np.asarray(episode["frames"][0])
            for action in (a for r in tool_calls(episode["records"]) for a in r.get("actions") or []):
                if action.get("state") == "GAME_OVER":
                    overs[clear_block.filled(np.asarray(episode["frames"][action["frame_after"]]), first, bars[0])] += 1
                    if action.get("auto_reset_frame") is not None:
                        after[clear_block.filled(np.asarray(episode["frames"][action["auto_reset_frame"]]), first,
                                                 bars[0])] += 1
                if action["action"] == "RESET":
                    after[clear_block.filled(np.asarray(episode["frames"][action["frame_after"]]), first,
                                             bars[0])] += 1
        d = dependence[0] if dependence else {}
        check(len(regular) == 1 and regular[0]["rows"] == [63, 63] and regular[0]["cols"] == [0, 63]
              and bars == [(63, 0, 63, 63)] and d.get("region") == regular[0]["id"],
              f"{version}: one regular region, rows 63-63 cols 0-63, the box Fix B's bar detector finds ({bars})")
        check(d["same_amount"] == 2 and set(d["actions"]) == {"ACTION6"}
              and lines[0].startswith("    - does not depend on the action: changed by 2 cells after every "
                                      "screen-changing click")
              and "the amount was the same whatever cell was clicked" in lines[0],
              f"{version}: changed by the same amount whatever cell was clicked ({len(d['clicked_cells'])} cells)")
        check({int(k): n for k, n in d["game_overs"].items()} == dict(overs)
              and {int(k): n for k, n in d["after_restarts"].items()} == dict(after) and sum(overs.values()) > 0,
              f"{version}: at the {sum(overs.values())} game overs and {sum(after.values())} restarts the counts are "
              f"Fix B's ({dict(overs)}, {dict(after)})")
        check(all(D1_LINE.match(line) for line in lines) and evidence["region_sentence"] == fix_d.REGION_SENTENCE,
              f"{version}: every D1 line well-formed; the sentence follows")


def d1_issue16_checks(runs: dict[str, Any], fixd: dict[str, Any]) -> None:
    print("D1 on #16's round 5 (ft09: seed 5's clear; vc33: the region with row 0)")
    report, messages, _parent = fixd["ft09-v4 round 5"]
    user = messages[1]["content"]
    d = report["frame_evidence"]["region_dependence"][0]
    block = next(b for b in report["clear_blocks"]["blocks"] if b["seed"] == 5)
    line = "    - at the clear (seed 5): 6 / 64 differ from the start, on the frame before the clearing action"
    check(d["clears"] == [{"seed": 5, "filled": 6}] and block["facts"]["bars"][0]["at_clear"] == 6 and line in user,
          f"ft09: the count at seed 5's clear is Fix B's (6 / 64), in the Meta input: {line.strip()!r}")
    report, messages, _parent = fixd["vc33-v4 round 5"]
    regular = [r for r in report["frame_evidence"]["regions"] if r["kind"] == "regular"]
    lines = d1_lines(report)
    check(len(regular) == 1 and regular[0]["rows"][0] == 0 and lines and all(D1_LINE.match(x) for x in lines)
          and all(x in messages[1]["content"] for x in lines),
          f"vc33: the regular region (rows {regular[0]['rows'] if regular else '?'}) gets well-formed D1 lines: "
          f"{lines[0].strip()[:110] if lines else ''}")
    code = "\n".join(inspect.getsource(f) for f in (frame_evidence.region_dependence, frame_evidence.dependence_lines,
                                                  frame_evidence._regular_lines))
    check(not re.search(r"\b6[34]\b", code) and not GAME_NAMES.search(code),
          "D1's code names no row, size or game: nothing is hard-coded to row 63")


def synthetic(clicks: list[tuple[int, int]], change: Any) -> dict[str, Any]:
    """One synthetic episode on an 8x8 screen: each click (row, col) changes
    the cells `change(step, click, frame)` returns."""
    frames = [np.zeros((8, 8), dtype=np.int16)]
    actions = []
    for step, (row, col) in enumerate(clicks, start=1):
        frame = frames[-1].copy()
        for r, c in change(step, (row, col), frame):
            frame[r, c] = 1 - frame[r, c]
        frames.append(frame)
        actions.append({"action_index": step, "turn": 1, "action": "ACTION6", "args": {"x": col, "y": row},
                        "frame_before": step - 1, "frame_after": step, "state": "NOT_FINISHED",
                        "n_changed": int((frames[-2] != frame).sum())})
    return {"seed": 1, "records": [{"type": "tool_call", "turn": 1, "actions": actions}], "frames": frames}


def d1_synthetic_checks() -> None:
    print("D1 on synthetic episodes: no every-step region; a region whose change depends on the clicked cell")
    corners = [(0, 0), (0, 7), (7, 0), (7, 7)]
    none = synthetic(corners, lambda _s, click, _f: [click])
    evidence = frame_evidence.build([none], dependence=True, sentence=fix_d.REGION_SENTENCE)
    rendered = frame_evidence.render(evidence, "v1")
    check(not [r for r in evidence["regions"] if r["kind"] == "regular"] and "region_dependence" not in evidence
          and fix_d.REGION_SENTENCE not in rendered and "    - " not in rendered.split("B. ")[1].split("C. ")[0]
          and rendered == frame_evidence.render(frame_evidence.build([none]), "v1"),
          "no regular region: no D1 line and no sentence (the text is #20's)")

    filled_so_far = {"n": 0}

    def counter(_step: int, click: tuple[int, int], _frame: np.ndarray) -> list[tuple[int, int]]:
        size = 1 if click == (1, 1) else 3   # the amount depends on the cell clicked
        cells = [(7, (filled_so_far["n"] + i) % 8) for i in range(size)]
        filled_so_far["n"] += size
        return cells

    depends = synthetic([(1, 1), (3, 5), (1, 1), (3, 5), (1, 1)], counter)
    evidence = frame_evidence.build([depends], dependence=True, sentence=fix_d.REGION_SENTENCE)
    lines = frame_evidence.dependence_lines(evidence["region_dependence"][0])
    check(lines[0].startswith("    - depends on the action: changed after 5 of the 5 screen-changing clicks")
          and lines[1] == "      by clicked cell: (1,1) x3: 1 cell; (3,5) x2: 3 cells"
          and all(D1_LINE.match(line) for line in lines),
          f"a region changed by 1 cell after clicks at (1,1) and 3 after clicks at (3,5) depends on the action, "
          f"with the per-cell amounts: {lines[1].strip()!r}")


# ---------------------------------------------------------------------------
# D2a, D2b
# ---------------------------------------------------------------------------


def d2a_checks(runs: dict[str, Any], fixd: dict[str, Any]) -> None:
    print("D2a: text not in v0 under the 'unverified' header (#20's v3, #20's round-3 input)")
    run, _archive = runs["ft09-v6c"]
    cfg = game_cfg("ft09", CONFIG)
    v3 = load_harness("v3", os.path.join(run, "harnesses"))
    reference = fix_d.reference_v0(cfg)
    section = fix_d.harness_section(v3, reference)
    head = section.index(fix_d.UNVERIFIED_HEADER)
    above, below = section[:head], section[head:]
    check(v3.prompts["strategy"] in below and v3.prompts["strategy"] not in above
          and f'--- prompt "strategy" ---\n{fix_d.MOVED_TEXT}' in above,
          "v3's strategy prompt (not in v0) is under the header; its place in PROMPTS keeps a pointer")
    check(v3.prompts["system"] in above and v3.prompts["format"] in above and v3.prompts["system"] not in below
          and v3.prompts["format"] not in below and section.count(fix_d.UNVERIFIED_HEADER) == 1,
          "v0's system and format prompts stay where they were, not under the header")
    check("--- skill find_clickable_blocks ---\n" + v3.skills["find_clickable_blocks"].rstrip() in below
          and "--- skill grid_region ---\n" + v3.skills["grid_region"].rstrip() in above
          and all(f"{i}. {s}" in above for i, s in enumerate(v3.steps, start=1)),
          "the Meta-written skill is under the header; v0's skills and the six v0 steps stay in place")
    v0 = load_harness("v0", os.path.join(run, "harnesses"))
    check(fix_d.harness_section(v0, reference) == fix_d.harness_section(v0, None)
          and fix_d.UNVERIFIED_HEADER not in fix_d.harness_section(v0, reference)
          and (v0.prompts, v0.steps, v0.skills) == (reference.prompts, reference.steps, reference.skills),
          "with v0 as the parent there is no header and the section is #20's; the run's v0 is the seed v0")
    user = fixd["ft09-v6c round 3"][1][1]["content"]
    harness_part = user[:user.index("ANALYSIS OF ")]
    check(harness_part.count(fix_d.UNVERIFIED_HEADER) == 1 and CLAIM in harness_part.split(fix_d.UNVERIFIED_HEADER)[1],
          f"#20's round-3 input (parent v2): {CLAIM!r} is under the header")


def d2b_checks(fixd: dict[str, Any], built20: dict[str, Any]) -> None:
    print("D2b: the claims-review paragraph after C1's, the reply-format line")
    with open(os.path.join(fix_d.PROMPTS_DIR, "fix_d_review.md"), encoding="utf-8") as handle:
        stored = handle.read()
    with open(os.path.join(fix_d.PROMPTS_DIR, "fix_d_regions.md"), encoding="utf-8") as handle:
        stored_sentence = handle.read()
    check(fix_d.REVIEW == stored.strip() and fix_d.REVIEW.startswith('Text under "Written by earlier Meta LLM rounds"')
          and fix_d.REVIEW.endswith("must not stay in the harness after your edits.")
          and fix_d.REGION_SENTENCE == stored_sentence.strip()
          and fix_d.REGION_SENTENCE.startswith("A region that changes on every action")
          and fix_d.REGION_SENTENCE.endswith("not assumed."),
          "the two fixed texts are evolve/prompts/fix_d_review.md and fix_d_regions.md, read verbatim")
    systems = {name: messages[0]["content"] for name, (_r, messages, _p) in fixd.items()}
    system = systems["ft09-v6c round 3"]
    system20 = built20["ft09-v6c round 3"][1][0]["content"]
    check(len(set(systems.values())) == 1 and system.count(fix_d.REVIEW) == 1
          and system.endswith("\n" + fix_c.PRECEDENCE + "\n\n" + fix_d.REVIEW + "\n"),
          "the paragraph is in the system prompt once, right after C1's, the same bytes for every input")
    check(system.replace(fix_d.FORMAT_LINE.format(), "", 1) == system20 + "\n" + fix_d.REVIEW + "\n"
          and fix_d.FORMAT_LINE.format().startswith(' "claims_review": [{"claim"'),
          "apart from that, the system prompt is #20's with one reply-format line for claims_review")


# ---------------------------------------------------------------------------
# D2c
# ---------------------------------------------------------------------------


@dataclass
class Replies:
    """A Meta LLM stand-in that answers with the given texts in order and
    keeps what it was sent."""

    texts: list[str]
    seen: list[list[dict[str, str]]] = field(default_factory=list)
    model: str = "replies"
    usage: Usage = field(default_factory=Usage)

    def complete(self, messages, max_tokens=None) -> ModelResponse:
        self.seen.append(messages)
        reply = self.texts[min(len(self.seen) - 1, len(self.texts) - 1)]
        return ModelResponse(text=reply, tokens_in=100, tokens_out=100, latency_ms=1)


def payload(review: list[dict[str, str]] | None, edits: list[dict[str, Any]]) -> str:
    body: dict[str, Any] = {"analysis": "scripted"}
    if review is not None:
        body["claims_review"] = review
    body["edits"] = edits
    return json.dumps(body)


TIPS = {"op": "add", "target": "prompt", "name": "tips", "rationale": "r",
        "content": "TIPS\n- Note which cells each click changes."}
DELETE = [{"claim": CLAIM, "decision": "delete", "fact": "64 / 64 differ from the start at each game over"}]


def d2c_unit_checks(fixd: dict[str, Any]) -> None:
    print("D2c on #20's round-3 input (parent v2): the check, the one retry, what is logged")
    report, _messages, parent = fixd["ft09-v6c round 3"]
    cfg = game_cfg("ft09", CONFIG)
    removed = {"op": "edit", "target": "prompt", "name": "strategy", "rationale": "the measured facts",
               "content": parent.prompts["strategy"].replace("- " + CLAIM + " (teal->lime).\n", "")}
    assert CLAIM not in removed["content"] and removed["content"] != parent.prompts["strategy"]

    def run(texts: list[str], retry: bool = True) -> tuple[Any, dict[str, Any], Replies]:
        client = Replies(texts)

        def ask(feedback: str | None) -> dict[str, Any]:
            return meta_edits(report, parent, cfg, client, feedback=feedback)

        first = ask(None)
        meta, record = fix_d.review(first, [], parent, ask, None, retry=retry)
        return meta, record, client

    meta, record, client = run([payload(DELETE, [TIPS]), payload(DELETE, [TIPS])])
    retry_message = client.seen[1][1]["content"].split("FEEDBACK ON YOUR PREVIOUS ATTEMPT THIS ROUND\n")[-1]
    check(len(client.seen) == 2 and record["retried"] and f'- "{CLAIM}" (delete)' in retry_message
          and retry_message == record["retry_feedback"],
          "a claim marked delete and left in the child: one retry message listing it")
    check([c["claim"] for c in record["stale_claim_kept"]] == [CLAIM] and record["stale_claim_kept"][0]["in_parent"]
          and [e["name"] for e in meta["edits"]] == ["tips"] and record["first_meta"]["edits"] == meta["edits"],
          "still there after the retry: stale_claim_kept; the reply's edits all go on to Validate (none dropped)")
    lines = fix_d.store_entries(3, "v3", {"attempt": 1, "fix_d": record})
    check([(e["type"], e["reason"], e["content"]) for e in lines] == [("stale_claim_kept", "stale_claim_kept", CLAIM)],
          "the rejected_edits.jsonl line: type and reason stale_claim_kept, the claim as content")

    meta, record, client = run([payload(DELETE, [removed, TIPS])])
    check(len(client.seen) == 1 and not record["retried"] and not record["stale_claim_kept"]
          and not fix_d.store_entries(3, "v3", {"attempt": 1, "fix_d": record}),
          "a reply whose edits remove the claim: no retry, nothing logged")
    meta, record, client = run([payload(DELETE, [TIPS]), payload(DELETE, [removed])])
    check(len(client.seen) == 2 and record["retried"] and not record["stale_claim_kept"]
          and [e["name"] for e in meta["edits"]] == ["strategy"],
          "a retry that removes it: nothing logged, the retry's reply goes on")
    meta, record, client = run([payload(None, [TIPS])])
    lines = fix_d.store_entries(3, "v3", {"attempt": 1, "fix_d": record})
    check(len(client.seen) == 1 and record["no_claims_review"] == [1] and [e["type"] for e in lines] ==
          ["no_claims_review"] and [e["name"] for e in meta["edits"]] == ["tips"],
          "a reply with no claims_review: no_claims_review logged, its edits go on")
    meta, record, client = run([payload(DELETE, [TIPS])], retry=False)
    check(len(client.seen) == 1 and [c["claim"] for c in record["stale_claim_kept"]] == [CLAIM],
          "the round's retry already used: stale_claim_kept at once, no second call")
    meta, record, client = run([payload(DELETE, [TIPS]), "not json"])
    check(record.get("retry_unparsed") and [e["name"] for e in meta["edits"]] == ["tips"]
          and [c["claim"] for c in record["stale_claim_kept"]] == [CLAIM],
          "a retry reply that cannot be parsed: the first reply's edits go on, the claim is logged")
    misquote = [{"claim": "The goal is to fill the bar completely", "decision": "fix", "fact": "f"},
                {"claim": "There are 8 clickable blocks", "decision": "keep", "fact": "f"}]
    meta, record, client = run([payload(misquote, [TIPS])])
    checked = record["calls"][0]["checked"]
    check(len(client.seen) == 1 and len(checked) == 1 and not checked[0]["in_parent"] and not record["stale_claim_kept"]
          and record["calls"][0]["items"][1]["decision"] == "keep",
          "a claim not quoted exactly (not in the parent) cannot be left in it; keep is not checked")


@dataclass
class ReviewMeta:
    """Loop Meta LLM: round 1 marks the claim delete and leaves it twice
    (one retry), round 2 has no claims_review."""

    seen: list[list[dict[str, str]]]
    model: str = "review-meta"
    usage: Usage = field(default_factory=Usage)

    def complete(self, messages, max_tokens=None) -> ModelResponse:
        self.seen.append(messages)
        user = messages[-1]["content"]
        rounds = sum(1 for m in self.seen if "FEEDBACK ON YOUR PREVIOUS ATTEMPT" not in m[-1]["content"])
        if rounds == 1:
            reply = payload(DELETE, [TIPS])
        else:
            reply = payload(None, [{**TIPS, "name": "tips2", "content": "TIPS2\n- Count the cells."}])
        del user
        return ModelResponse(text=reply, tokens_in=100, tokens_out=100, latency_ms=1)


def loop_checks(runs: dict[str, Any]) -> None:
    print("D2c through the loop (ft09, scripted, 2 rounds, run started from #20's v2 with --start-harness)")
    from evolve_run import start_from
    from scorer.tests20 import RuleExtractor
    from scorer.tests17 import NotesPlayer

    cfg = game_cfg("ft09", CONFIG)
    cfg["budget"] |= {"max_actions": 40, "max_turns": 10}
    root = tempfile.mkdtemp(prefix="loop22_")
    run20, _archive = runs["ft09-v6c"]
    source = os.path.join(run20, "harnesses", "v2")
    note = start_from(source, root)
    v0 = load_harness("v0", os.path.join(root, "harnesses"))
    original = load_harness("v2", os.path.join(run20, "harnesses"))
    check(note.startswith("v0 copied from") and (v0.prompts, v0.steps, v0.skills)
          == (original.prompts, original.steps, original.skills) and v0.parent is None
          and v0.edits[0]["source"] == "start-harness",
          f"--start-harness: v0 is a copy of {os.path.basename(source)} ({note[:40]}...)")
    check(start_from(source, root).endswith("(checked on resume)"), "on resume the same harness is accepted")
    try:
        start_from(os.path.join(run20, "harnesses", "v3"), root)
        refused = False
    except SystemExit:
        refused = True
    check(refused, "on resume another harness is refused")

    players = {1: lambda: NotesPlayer(list(GAME_OVER_THEN_WIN["ft09"])), 2: lambda: ScriptedPlayer(list(WIN["ft09"]))}
    seen: list[list[dict[str, str]]] = []
    archive = loop.run(cfg, loop.Paths(root, title="self-test"), 2,
                       lambda seed: players.get(seed, lambda: ScriptedPlayer(list(NO_SOLUTION["ft09"])))(),
                       lambda: ReviewMeta(seen), log=lambda _m: None, fact_factory=RuleExtractor)
    systems = {m[0]["content"] for m in seen}
    check(len(seen) == 3 and len(systems) == 1 and fix_d.REVIEW in seen[0][0]["content"]
          and "CLAIMS REVIEW" in seen[1][1]["content"] and CLAIM in seen[1][1]["content"].split("FEEDBACK")[-1],
          f"{len(seen)} Meta calls: round 1, its one retry (listing the claim), round 2; one system prompt")
    first_user = seen[0][1]["content"]
    check(first_user.count(fix_d.UNVERIFIED_HEADER) == 1 and fix_d.REGION_SENTENCE in first_user
          and "    - does not depend on the action: changed by 2 cells" in first_user
          and "    - at the 1 game over: 64 / 64 differ from the start; after the 1 restart: 0 / 64" in first_user,
          "round 1's input: the strategy prompt under the header, D1's lines (seed 1's game over) and the sentence")
    attempts = json.load(open(os.path.join(root, "reports", "round_1", "attempts.json"), encoding="utf-8"))
    validation = json.load(open(os.path.join(root, "reports", "round_1", "validation.json"), encoding="utf-8"))
    fix = attempts[0]["fix_d"]
    passed = [p["edit"]["name"] for p in validation["attempts"][-1]["passed"]]
    check(fix["retried"] and [c["claim"] for c in fix["stale_claim_kept"]] == [CLAIM] and passed == ["tips"],
          f"round 1: retried, the claim still in the child -> stale_claim_kept; the edit passed Validate ({passed})")
    store = [json.loads(line) for line in open(os.path.join(root, STORE_FILE), encoding="utf-8")]
    kinds = sorted((e["round"], e["type"]) for e in store if e["type"] in ("stale_claim_kept", "no_claims_review"))
    check(kinds == [(1, "stale_claim_kept"), (2, "no_claims_review")],
          f"rejected_edits.jsonl: {kinds}")
    second = archive["rounds"][2]
    v2_entry = next(v for v in archive["versions"] if v["version"] == "v2")
    check(second["round"] == 2 and v2_entry["fix_d"]["no_claims_review"] == 1
          and next(v for v in archive["versions"] if v["version"] == "v1")["fix_d"]["retries"] == 1
          and v2_entry["meta_tokens"] > 0,
          f"round 2 went on to the gate ({second['decision']}); the archive keeps each round's review record")
    v1 = next(v for v in archive["versions"] if v["version"] == "v1")
    check(v1["meta_tokens"] >= 400, f"round 1's Meta tokens count both replies ({v1['meta_tokens']})")
    with open(os.path.join(root, "CHANGELOG.md"), encoding="utf-8") as handle:
        changelog = handle.read()
    check("- start: v0 copied from" in changelog and "seed: issue #8's harness" not in changelog,
          "the CHANGELOG says where v0 came from")

    from evolve import smoke

    results: list[tuple[str, Any, str]] = []
    reply = payload([{"claim": "TIPS", "decision": "keep", "fact": "f"}], [])
    smoke._issue22_checks(cfg, root, loop.Paths(root), archive, lambda *item: results.append(item),
                          lambda: Replies([reply]))
    check(len(results) == 3 and all(r[1] is True for r in results),
          f"the smoke job's three Fix D checks pass on this run: {[(r[0], r[1]) for r in results]}")


# ---------------------------------------------------------------------------
# Determinism and leaks
# ---------------------------------------------------------------------------


def determinism_checks(runs: dict[str, Any], fixd: dict[str, Any]) -> None:
    print("determinism: the Fix D inputs built twice are the same bytes")
    again = inputs(runs, CONFIG)
    for name, (_report, messages, _parent) in fixd.items():
        check(text(messages) == text(again[name][1]), f"{name}: built twice, identical")


def leak_hits(game: str, text_: str) -> Counter:
    """Every match of the leak scanner's patterns, counted."""
    from scorer.tests import LEAK_PATTERNS

    return Counter(f"{fact}: {m.group(0)}" for fact, patterns in LEAK_PATTERNS[game].items()
                   for pattern in patterns for m in re.finditer(pattern, text_, re.IGNORECASE))


def leak_checks(fixd: dict[str, Any], built20: dict[str, Any]) -> None:
    print("leak test: the new texts, D1's lines and the Fix D inputs (#22)")
    for name, value in FIXED_TEXTS.items():
        problems = [p for g in GAMES for p in leaks(g, value)]
        for pattern, what in ((GAME_NAMES, "a game name"), (COLOUR_NAME, "a colour"), (re.compile(r"\d"), "a digit"),
                              (re.compile(r"\bbar\b", re.IGNORECASE), "the bar")):
            hit = pattern.search(value)
            if hit:
                problems.append(f"{what}: {hit.group(0)!r}")
        check(problems == [], f"{name}: no game knowledge {problems or ''}")
    code = inspect.getsource(fix_d)
    check(all(leaks(g, code) == [] for g in GAMES) and not GAME_NAMES.search(code),
          "evolve/fix_d.py: no game notes, no game name")
    for name, (report, messages, _parent) in fixd.items():
        game = name.split("-")[0]
        lines = d1_lines(report)
        bad = [x for x in lines if leaks(game, x) or COLOUR_NAME.search(x) or ROLE_WORDS.search(x)]
        check(lines and not bad, f"{name}: {len(lines)} D1 lines, counts only: no role, colour or game fact {bad[:1]}")
        full = "\n\n".join(m["content"] for m in messages)
        before = leak_hits(game, "\n\n".join(m["content"] for m in built20[name][1]))
        check(leak_hits(game, full) == before,
              f"{name}: the leak scanner finds nothing in the Fix D input that #20's input of the same round does "
              f"not have {dict(before) or ''}")


@dataclass
class ReplayStub:
    """The replay test's model stand-in: the Meta LLM marks the claim delete
    and edits it out (input 2) or says the region is a click counter; the
    fact-check extractor finds no claim."""

    model: str = "replay-stub"
    usage: Usage = field(default_factory=Usage)

    def complete(self, messages, max_tokens=None) -> ModelResponse:
        if messages[0]["content"].startswith("You extract checkable factual claims"):
            return ModelResponse(text=json.dumps({"claims": []}), tokens_in=10, tokens_out=10, latency_ms=1)
        user = messages[-1]["content"]
        edits = [{"op": "add", "target": "prompt", "name": "tips", "rationale": "the bar on row 63 is a counter of "
                  "clicks: at each game over 64 / 64 differ from the start", "content": "TIPS\n- Count your clicks."}]
        if "CURRENT HARNESS v2" in user:
            strategy = user.split('--- prompt "strategy" ---\n')[-1].split("\n\n--- skill")[0]
            edits.append({"op": "edit", "target": "prompt", "name": "strategy", "rationale": "measured",
                          "content": strategy.replace("- " + CLAIM + " (teal->lime).\n", "")})
        reply = payload(DELETE, edits)
        return ModelResponse(text=reply, tokens_in=10, tokens_out=10, latency_ms=1)


def replay_checks() -> None:
    print("offline replay test: the script end to end (stub model, 1 output per input and condition)")
    from analysis import issue22_replay as replay

    out = tempfile.mkdtemp(prefix="replay22_")
    code = replay.main(["--n", "1", "--out", out], client_factory=lambda _cfg: ReplayStub())
    rows = json.load(open(os.path.join(out, "table.json"), encoding="utf-8"))["rows"]
    check(code == 0 and all(rows[c]["outputs"] == 1 for c in replay.CELLS)
          and all(rows[c]["counter"] == 1 for c in replay.CELLS) and rows["2D"]["claim_marked_and_removed"] == 1
          and rows["2C"]["claim_marked_and_removed"] == 1 and os.path.exists(os.path.join(out, "table.md")),
          "the four inputs rebuilt and hash-checked, one output each saved and labelled; the counter rule and the "
          "input-2 claim check (marked delete and edited out) count it")
    again = replay.main(["--n", "1", "--out", out], client_factory=lambda _cfg: None)
    check(again == 0, "a rerun requests nothing already saved or labelled (resumable)")


def main() -> list[str]:
    runs = {game: unpack(game) for game in GAMES}
    runs["ft09-v6c"] = unpack20()
    config_checks()
    built20 = unchanged_checks(runs)
    fixd = inputs(runs, CONFIG)
    d1_run20_checks(runs)
    d1_issue16_checks(runs, fixd)
    d1_synthetic_checks()
    d2a_checks(runs, fixd)
    d2b_checks(fixd, built20)
    d2c_unit_checks(fixd)
    determinism_checks(runs, fixd)
    leak_checks(fixd, built20)
    replay_checks()
    loop_checks(runs)
    return d1_lines(fixd["ft09-v6c round 3"][0])


if __name__ == "__main__":
    main()
    print("all #22 self-tests passed")
