"""Stage 2 · Propose: edits from deterministic rules and from the Meta LLM.

Rule-based edits come straight out of the Analyze report and need no model:

- add:    promote an inline helper the player keeps writing itself (defined in
          >= `promote_min_episodes` episodes, or called >= `promote_min_calls`
          times) into a skill, so later players get it for free.
- delete: drop a skill that has never been called in >= `delete_min_episodes`
          evaluated episodes carrying that exact source.
- merge:  collapse skills whose bodies are identical up to the name.

The Meta LLM (optional; on for this run) sees the report and the full current
harness and returns semantic edits on skills, prompts and steps. Every edit is
tagged with its source, so the report can split rule-based from Meta LLM edits.
Nothing is applied here: Validate decides what survives.
"""

from __future__ import annotations

import ast
import json
import re
from typing import Any

from evolve import fix_c, fix_d, fix_f, fix_g
from evolve.edits import RESERVED_NAMES
from evolve.action_loop import action_record_cfg
from evolve.harness import Harness, api_doc
from evolve.score import cost_scale, past_level1
from evolve.sandbox import ALLOWED_IMPORTS, function_key
from scorer import parts_disclosed


# ---------------------------------------------------------------------------
# Rule-based
# ---------------------------------------------------------------------------


def _with_docstring(source: str, note: str) -> str:
    tree = ast.parse(source)
    node = tree.body[0]
    if isinstance(node, ast.FunctionDef) and ast.get_docstring(node) is None:
        node.body.insert(0, ast.Expr(ast.Constant(note)))
    return ast.unparse(ast.fix_missing_locations(tree))


def rule_edits(report: dict[str, Any], parent: Harness, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    rules = cfg["rules"]
    edits: list[dict[str, Any]] = []

    promoted = 0
    for helper in report["inline_helpers"]:
        if promoted >= int(rules["max_promotions"]):
            break
        often = (
            helper["episodes_defined"] >= int(rules["promote_min_episodes"])
            or helper["calls"] >= int(rules["promote_min_calls"])
        )
        name = helper["name"]
        if not often or name in parent.skills or name in RESERVED_NAMES:
            continue
        names = [name] + helper["other_names"]
        edits.append(
            {
                "op": "add",
                "target": "skill",
                "name": name,
                "content": _with_docstring(
                    helper["source"],
                    f"Promoted from the player's own inline helper "
                    f"(defined in {helper['episodes_defined']} episodes, called "
                    f"{helper['calls']} times).",
                ),
                "rationale": (
                    f"inline helper defined in {helper['episodes_defined']} episode(s), "
                    f"{helper['turns_defined']} turn(s), called {helper['calls']} times"
                ),
                "source": "rule",
                # Validate replays the parent's episodes with these inline
                # definitions removed, so the promoted skill is what runs.
                "replay_strip": [[n, helper["key"]] for n in names],
                "replay_rename": {other: name for other in helper["other_names"]},
            }
        )
        promoted += 1

    for name, stats in report["skill_stats"].items():
        if (
            stats["calls"] == 0
            and stats["lifetime_calls"] == 0
            and stats["lifetime_episodes"] >= int(rules["delete_min_episodes"])
        ):
            edits.append(
                {
                    "op": "delete",
                    "target": "skill",
                    "name": name,
                    "rationale": f"never called in {stats['lifetime_episodes']} evaluated episodes",
                    "source": "rule",
                }
            )

    by_key: dict[str, list[str]] = {}
    for name, source in parent.skills.items():
        try:
            node = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef))
        except (SyntaxError, StopIteration):
            continue
        by_key.setdefault(function_key(node), []).append(name)
    for names in by_key.values():
        if len(names) < 2:
            continue
        keep = max(names, key=lambda n: report["skill_stats"].get(n, {}).get("calls", 0))
        edits.append(
            {
                "op": "merge",
                "target": "skill",
                "names": sorted(names),
                "name": keep,
                "content": parent.skills[keep],
                "rationale": f"identical bodies: {', '.join(sorted(names))}",
                "source": "rule",
                "replay_rename": {n: keep for n in names if n != keep},
            }
        )
    return edits


# ---------------------------------------------------------------------------
# Meta LLM
# ---------------------------------------------------------------------------

META_SYSTEM = """\
You improve the harness that a game-playing language model (the "player") uses
on {scope} of an ARC-AGI-3 game. You never play. You read evidence from the
player's last episodes and propose edits to its harness.

HOW THE PLAYER WORKS
Each turn the player gets a system prompt rendered from its harness, plus the
current observation, the result of its last code cell, recent actions{player_extra} and its
notes. It replies with a short line of reasoning per step of the turn
procedure, then one Python code block, which runs in a sandbox and acts on the
game through action(). At most {cap} actions per turn; {max_actions} actions
per episode.

THE HARNESS (what you may edit)
- prompts: named texts placed in the system prompt. "system" (the rules) and
  "format" (the reply format) are core: you may edit them but not delete them.
  Other prompts are rendered between them in order.
- steps: the numbered turn procedure (between {min_steps} and {max_steps} steps).
  "{{cap}}" inside a step is replaced by the per-turn action cap.
- skills: Python functions preloaded into the sandbox and documented to the
  player by signature + docstring. A skill may call the sandbox API (including
  action(), which counts against the player's caps) and other skills.

The sandbox API is fixed and NOT editable:
{api}

SANDBOX RULES (a skill that breaks them is rejected)
- imports only from: {imports}; no attribute starting with "_"; no open, exec,
  eval, getattr, setattr, globals, randomness, time, or bare `except:`.
- Exactly one top-level function per skill, named as the skill, with a
  docstring. At most {max_skill_lines} lines.

SCORE (what you are optimising)
{score}
COST per episode, in [0, 1]: the mean of tokens / {cap_tokens}, model calls /
{cap_calls} and actions / {cap_actions}. GATE SCORE = progress - {lam} * cost.
A version plays {n_episodes} episodes. It is accepted if its mean gate score
beats its parent's and its worst episode's gate score is at most {delta} below
the parent's worst. If the two mean progress scores are within {eps}, the
cheaper version wins instead. So a version that needs fewer tokens or turns to
reach the same progress is an improvement too.

VALIDATION (edits that fail are dropped)
- every skill you add, edit or merge needs a "test": a short Python snippet
  that calls it and asserts something true. It runs in the sandbox on real
  recorded game states (start, middle, late).
- your edits are replayed against the recorded episodes; a skill that raises
  where the old one did not, or a merge that changes behaviour, is dropped.
- FACT-CHECK: the factual claims about the game in every edit (prompt text,
  steps, and what a skill's code and docstring assume -- e.g. what an action
  does, which colour or object is the player, where things are, what the goal
  requires) are tested against the game itself. An edit containing a claim the
  game contradicts is dropped. Claims that cannot be tested are kept and
  flagged. Write down only what the evidence establishes.
- SKILL NAMES: after each edit, every text of the harness (prompts, steps,
  skill docstrings and skill code) may name only skills that exist in it.
  Text of the form name(...) and a backticked identifier are read as skill
  names. An edit that leaves a name that is neither a skill of the edited
  harness nor part of the sandbox API is dropped: for example a prompt that
  tells the player to call a skill you did not add (or whose add was
  dropped), or a delete that leaves the old name in a prompt or step.
{checks16}- prompts must stay under {max_prompt_chars} characters each and the whole
  system prompt under {max_system_chars}; steps under {max_step_chars} each.

EDIT FORMAT
Reply with one JSON object and nothing else:
{{"analysis": "<2-4 sentences: what is limiting the score, citing evidence>",
{claims_line} "edits": [<at most {max_edits} edits>]}}
Each edit is one of:
 {{"op":"add","target":"skill","name":N,"content":SOURCE,"test":CODE,"rationale":R}}
 {{"op":"edit","target":"skill","name":N,"content":SOURCE,"test":CODE,"rationale":R}}
 {{"op":"delete","target":"skill","name":N,"rationale":R}}
 {{"op":"merge","target":"skill","names":[A,B],"name":N,"content":SOURCE,"test":CODE,"rationale":R}}
{fix_f_format} {{"op":"add","target":"prompt","name":KEY,"content":TEXT,"rationale":R}}
 {{"op":"edit","target":"prompt","name":KEY,"content":FULL_NEW_TEXT,"rationale":R}}
 {{"op":"delete","target":"prompt","name":KEY,"rationale":R}}
{fix_g_format} {{"op":"add","target":"step","index":I,"content":TEXT,"rationale":R}}   (inserted before current step I; use n+1 to append)
 {{"op":"edit","target":"step","index":I,"content":TEXT,"rationale":R}}
 {{"op":"delete","target":"step","index":I,"rationale":R}}
 {{"op":"merge","target":"step","indices":[I,J],"content":TEXT,"rationale":R}}
Step indices always refer to the CURRENT numbering shown below, even if an
earlier edit in your list adds or removes a step.

GUIDANCE
- Base every edit on evidence in the analysis. Say which evidence in "rationale".
- Fewer, well-aimed edits beat many: each round is judged as a whole.
- Do not re-propose an edit that was already tried and rejected unless you
  change it in a way that addresses why it failed.
- Facts about this game that the evidence establishes (what an action does,
  where things are) are fair to write down; guesses presented as facts are not.
{fix_f_guidance}"""

# The SCORE paragraph. ls20's (#12/#14) names the goal's conditions and their
# weights; the text the Meta LLM reads for ls20 is unchanged by #15.
SCORE_DISCLOSED = """Goal progress, per episode, in [0, 1]. A Level-1 clear scores 1.0. Otherwise
the evaluator reads the game state after every action and scores the episode's
best state as the weighted sum of the goal's conditions:
  position {w_position} (progress along walkable paths from the start to the goal
           square), rotation {w_rotation} (the player's orientation matches the
           goal's), shape {w_shape}, colour {w_colour} (each 1 if it matches).
The analysis shows each episode's parts at its best state and which failed.
After the analysis JSON comes a FRAME EVIDENCE section: where the player's
block went and which other screen cells changed, measured by plain code from
the saved frames of the same episodes. It reports observations only."""

# #15: for a game whose scorer does not disclose its parts (ft09, vc33), the
# Meta LLM learns nothing about the goal from the score's description (the
# user's choice, 2026-11-25).
SCORE_UNDISCLOSED = """Goal progress, per episode, in [0, 1]. A Level-1 clear scores 1.0. Otherwise
the evaluator reads the game state after every action and scores the episode's
best state by how close it is to meeting the level's goal. How it measures
that is not disclosed: the analysis shows each episode's score only.
After the analysis JSON comes a FRAME EVIDENCE section: what each action did
on screen (where a moving block went or, in a game played by clicks, where
each click landed) and which other screen cells changed, measured by plain
code from the saved frames of the same episodes. It reports observations only."""


# #16: what the Meta LLM is told about the player's action record and the two
# new Validate checks, when the config turns them on. Empty otherwise, so the
# Meta prompt of #14/#15 configs is unchanged.
PLAYER_RECORD_TEXT = (", an ACTION RECORD (what each of its recent actions changed on\n"
                      "screen, measured from the frames; fixed, not part of the harness)")
STATE_CHANGE_TEXT = """\
- STATE CHANGE: a skill you add, edit or merge that takes actions (calls
  action(), itself or through another skill) is run once from up to 5 real
  states of the recorded episodes. If its actions change nothing, on screen
  or in the game state, apart from what changes after every action, from any
  of those states, it is dropped.
"""
REPEAT_TEXT = """\
- REPEATS: an edit that repeats one rejected earlier in this run (dropped at
  validation, or part of a version rejected at the gate) is dropped before
  any other check: the same skill code (names ignored), prompt or step text
  at least {similarity:.0%} similar, or the same skills deleted or merged. The
  REJECTED SINCE CURRENT PARENT section lists what failed on top of the
  current harness.
"""


# #17 (Fix B): what the Meta LLM is told about the "How the clear happened"
# blocks, when the config turns them on (appended to the SCORE paragraph).
CLEAR_TEXT = """For each cleared episode, the analysis has a "how_the_clear_happened" block
right before that episode's final notes, measured by plain code from the
frames and the per-step game state: the clearing step, the game overs and
restarts before it, how many actions after the last restart the clear came,
and the bar. A bar is a region that changed on every action that changed the
screen, found in the frames; "filled" counts its cells that differ from the
episode's first frame, read from the frame before the clearing action and
from the frame before the last restart. A warning says when the player's last
notes were written before the last restart. The frame evidence shows the
clearing step only as "level cleared at step N"."""


# #23: episodes go on past Level 1 (config `past_level1`). Appended to the
# SCORE paragraph; the Level-1 part above it is unchanged.
LEVELS_TEXT = """PAST LEVEL 1: an episode does not end at the Level-1 clear. It goes on to the
next level until every level is cleared, the episode's actions run out, or its
time runs out. The progress above is the Level-1 part; each level cleared
after Level 1 adds 1.0 (no partial credit inside those levels), so an episode
that clears Level 1 and two more levels scores 3.0. The analysis gives each
episode's levels completed and the action at which each level was cleared, and
the FRAME EVIDENCE is given per level (each level's screen is compared only
with itself)."""


def clear_block_on(cfg: dict[str, Any]) -> bool:
    return bool((cfg.get("analyze") or {}).get("clear_block"))


def issue16_texts(cfg: dict[str, Any]) -> dict[str, str]:
    validate_cfg = cfg.get("validate") or {}
    checks = ""
    if validate_cfg.get("state_change"):
        checks += STATE_CHANGE_TEXT
    if validate_cfg.get("repeat_check"):
        checks += REPEAT_TEXT.format(similarity=float((cfg.get("rules") or {}).get("reject_similarity", 0.9)))
    if fix_c.flags(cfg)["cite_check"]:  # #20, C3
        checks += fix_c.CITE_TEXT
    checks += fix_g.check_texts(cfg)  # #27
    return {"player_extra": (PLAYER_RECORD_TEXT if action_record_cfg(cfg) is not None else "") + fix_g.player_text(cfg),
            "checks16": checks}


def score_text(cfg: dict[str, Any]) -> str:
    if parts_disclosed(cfg):
        text = SCORE_DISCLOSED.format(**{f"w_{part}": weight for part, weight in cfg["score"]["weights"].items()})
    else:
        text = SCORE_UNDISCLOSED
    if clear_block_on(cfg):
        text += "\n" + CLEAR_TEXT
    return text + "\n" + LEVELS_TEXT if past_level1(cfg) else text


def _compact_report(report: dict[str, Any]) -> dict[str, Any]:
    compact = dict(report)
    # The Frame evidence section goes in as text, after the JSON; so does
    # "Rejected since current parent" (#16).
    compact.pop("frame_evidence", None)
    compact.pop("rejected_since_parent", None)
    # #17: the blocks' data copy; their text is in the episode digests.
    compact.pop("clear_blocks", None)
    # #20: the episode sections go in as text, after the frame evidence.
    compact.pop("episode_sections", None)
    # #25: the skill archive and F3 go in as text, after them.
    compact.pop("fix_f", None)
    compact.pop("fix_g", None)  # #27: its sections too
    helpers = []
    for helper in report["inline_helpers"][:6]:
        item = {k: v for k, v in helper.items() if k != "key"}
        item["source"] = item["source"][:1500]
        helpers.append(item)
    compact["inline_helpers"] = helpers
    compact["skill_stats"] = {
        name: {k: v for k, v in stats.items() if k != "source_hash"}
        for name, stats in report["skill_stats"].items()
    }
    return compact


def meta_messages(report: dict[str, Any], parent: Harness, cfg: dict[str, Any]) -> list[dict[str, str]]:
    budget, limits, meta = cfg["budget"], cfg["validate"], cfg["meta"]
    review = fix_d.flags(cfg)["claims_review"]
    scale = cost_scale(cfg)  # #23: fixed scales, not the (removed) limits
    system = META_SYSTEM.format(
        scope="Level 1 and the levels after it" if past_level1(cfg) else "Level 1",
        cap=budget["actions_per_turn"],
        max_actions=budget["max_actions"],
        min_steps=limits["min_steps"],
        max_steps=limits["max_steps"],
        api=api_doc(budget["actions_per_turn"], action_record_cfg(cfg) is not None),
        imports=", ".join(sorted(ALLOWED_IMPORTS)),
        max_skill_lines=limits["max_skill_lines"],
        delta=cfg["gate"]["delta"],
        lam=cfg["gate"]["lambda"],
        eps=cfg["gate"]["epsilon"],
        n_episodes=len(cfg["seeds"]),
        cap_tokens=scale["tokens"],
        cap_calls=scale["llm_calls"],
        cap_actions=scale["actions"],
        score=score_text(cfg),
        max_prompt_chars=limits["max_prompt_chars"],
        max_system_chars=limits["max_system_chars"],
        max_step_chars=limits["max_step_chars"],
        max_edits=meta["max_edits"],
        claims_line=fix_d.FORMAT_LINE.format() if review else "",
        **issue16_texts(cfg),
        **fix_f.meta_texts(cfg),
        **fix_g.meta_texts(cfg),
    )
    if fix_c.flags(cfg)["precedence"]:  # #20, C1: the same paragraph every round
        system += "\n" + fix_c.PRECEDENCE + "\n"
    if review:  # #22, D2b: right after C1's paragraph, the same text every round
        system += "\n" + fix_d.REVIEW + "\n"
    # #22, D2a: what is not in the seed v0 is shown under the "unverified"
    # header; without it the section is #20's text.
    reference = fix_d.reference_v0(cfg) if fix_d.flags(cfg)["harness_labels"] else None
    user = (
        f"CURRENT HARNESS {parent.version}\n\n"
        f"{fix_d.harness_section(parent, reference)}\n\n"
        f"ANALYSIS OF {parent.version}'s EPISODES (JSON)\n"
        f"{json.dumps(_compact_report(report), indent=1, ensure_ascii=False)}\n\n"
        f"{(report.get('frame_evidence') or {}).get('text') or 'FRAME EVIDENCE: not available.'}\n\n"
        + (f"{report['episode_sections']['text']}\n\n" if report.get("episode_sections") else "")
        + "".join(f"{text}\n\n" for text in fix_f.section_texts(report) + fix_g.section_texts(report))
        + (f"{report['rejected_since_parent']['text']}\n\n" if report.get("rejected_since_parent") else "")
        + "Propose your edits now. JSON only."
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def parse_meta_reply(text: str) -> tuple[str, list[Any]]:
    """(analysis, raw edits) from the Meta LLM's reply. Raises ValueError."""
    payload = parse_meta_payload(text)
    return str(payload.get("analysis", "")), payload["edits"]


def parse_meta_payload(text: str) -> dict[str, Any]:
    """The reply's JSON object (one with an "edits" list). Raises ValueError."""
    cleaned = re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL).strip()
    fenced = re.findall(r"```(?:json)?\s*\n(.*?)```", cleaned, flags=re.DOTALL)
    candidates = fenced + [cleaned]
    for candidate in candidates:
        start, end = candidate.find("{"), candidate.rfind("}")
        if start < 0 or end <= start:
            continue
        try:
            payload = json.loads(candidate[start : end + 1])
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict) and isinstance(payload.get("edits"), list):
            return payload
    raise ValueError("no JSON object with an 'edits' list in the Meta LLM reply")


def meta_edits(
    report: dict[str, Any], parent: Harness, cfg: dict[str, Any], client: Any,
    feedback: str | None = None,
) -> dict[str, Any]:
    messages = meta_messages(report, parent, cfg)
    if feedback:
        messages[-1]["content"] += f"\n\nFEEDBACK ON YOUR PREVIOUS ATTEMPT THIS ROUND\n{feedback}"
    response = client.complete(messages, max_tokens=int(cfg["meta"]["max_tokens"]))
    out: dict[str, Any] = {
        "reply": response.text,
        "tokens_in": response.tokens_in,
        "tokens_out": response.tokens_out,
        "finish_reason": response.raw_finish_reason,
        "prompt_chars": sum(len(m["content"]) for m in messages),
    }
    try:
        payload = parse_meta_payload(response.text)
    except ValueError as error:
        out.update(analysis="", edits=[], parse_error=str(error))
        return out
    analysis, edits = str(payload.get("analysis", "")), payload["edits"]
    if fix_d.flags(cfg)["claims_review"]:  # #22: what D2c reads
        out["claims_review_read"] = fix_d.read_review(payload)
    cap = int(cfg["meta"]["max_edits"])
    out["analysis"] = analysis
    out["edits"] = []
    out["over_cap"] = []
    for index, edit in enumerate(edits):
        tagged = dict(edit) if isinstance(edit, dict) else {"raw": edit}
        tagged["source"] = "meta"
        (out["edits"] if index < cap else out["over_cap"]).append(tagged)
    return out
