"""Fix C (issue #20): the Meta LLM trusts measured facts over the player's notes.

In #16, after the seed-5 clear, the Meta LLM took the player's old notes
("bar at 58/64") as the truth, made "fill the bar" the only goal and invented
a game-over rule. #17's Fix B put a measured "How the clear happened" block
next to the notes, but nothing said which to believe when they disagree.
Park & Choi (arXiv 2607.25152): a judge that reads only the agent's own
account is fooled, a stronger judge does not fix it, grounding the judge in
the real state does. Three parts, each switched on by the config's `fix_c`:

- C1 `precedence`: one fixed paragraph (prompts/precedence.md, read verbatim)
  at the end of the Meta LLM's system prompt, the same bytes every round.
- C2 `labels`: per episode, the measured facts (the Fix B block, if any, then
  the episode's own lines of the frame evidence) under MEASURED_LABEL, then
  the player's final notes, verbatim, under NOTES_LABEL. A section of its own
  after FRAME EVIDENCE; the notes and the block leave the analysis JSON. An
  episode with no notes has no notes header.
- C3 `cite_check` (off unless the config turns it on): in Validate, a Meta
  LLM edit whose fact-check claims state a game goal or rule must cite a
  measured fact in its rationale: "seed S step T" of an episode in the Meta
  input, or a line of the measured facts quoted exactly. Only that the cited
  step or line exists is checked, not what it means. An edit without one is
  dropped with the reason `uncited_claim`.

Every round, with or without a clear. Deterministic, no model call, no game
knowledge: the labels and the paragraph are fixed text; the rest is the
trajectory, the frames and the fact-check's existing claim extraction.
"""

from __future__ import annotations

import os
import re
from collections import Counter
from typing import Any

PROMPT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts", "precedence.md")
with open(PROMPT_FILE, encoding="utf-8") as _handle:
    PRECEDENCE = _handle.read().strip()

MEASURED_LABEL = "### Measured facts (from game data)"
NOTES_LABEL = "### Player notes (unverified, written by the player)"
NO_EVIDENCE = "- no frame evidence for this episode"
NOTES_CHARS = 800  # #17's cut of the final notes

# What C3 tells the Meta LLM, in the VALIDATION list (only when it is on).
CITE_TEXT = """\
- CITATIONS: an edit whose text states a game goal or a game rule (what an
  action does, what completing the level requires, what ends the game, what
  a colour or object is) must cite at least one measured fact in its
  "rationale": a step of an episode written as "seed S step T", or a line of
  the frame evidence or of a "Measured facts" section quoted exactly, in
  double quotes. Only that the cited step or line exists is checked. An
  edit without such a citation is dropped (uncited_claim).
"""


def flags(cfg: dict[str, Any]) -> dict[str, bool]:
    fix = cfg.get("fix_c") or {}
    return {key: bool(fix.get(key)) for key in ("precedence", "labels", "cite_check")}


# ---------------------------------------------------------------------------
# C2: the episode sections
# ---------------------------------------------------------------------------


def final_notes(records: list[dict[str, Any]]) -> str:
    """The player's notes at the end of the episode, as #17 showed them."""
    return (records[-1].get("notes") if records else "")[:NOTES_CHARS]


def entry(version: str, episode: dict[str, Any], block_lines: list[str] | None,
          evidence_lines: list[str], steps: int, notes: str) -> dict[str, Any]:
    return {"version": version, "episode": episode["episode"], "seed": episode.get("seed", episode["episode"]),
            "steps": steps, "measured": list(block_lines or []) + list(evidence_lines), "notes": notes}


def group_title(version: str, rejected: bool) -> str:
    return (f"EPISODES OF {version}{' (rejected at the Gate)' if rejected else ''}: for each episode, the "
            "measured facts, then the player's notes.")


def render(groups: list[dict[str, Any]]) -> str:
    parts = []
    for group in groups:
        lines = [group_title(group["version"], group["rejected"])]
        for item in group["entries"]:
            lines += ["", f"## {item['version']}, seed {item['seed']}", MEASURED_LABEL]
            lines += item["measured"] or [NO_EVIDENCE]
            if item["notes"].strip():
                lines += [NOTES_LABEL, item["notes"]]
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


# ---------------------------------------------------------------------------
# C3: the cite check
# ---------------------------------------------------------------------------

# Claim kinds of the fact-check's extraction (evolve/factcheck.py) that state
# a game goal or rule. Not "location" (where something is) or "skill_output"
# (what a function of the harness returns).
GOAL_RULE_KINDS = ("goal_requirement", "move", "rotation_cause", "count", "colour_role", "other")
STEP_CITE = re.compile(r"\bseed\s+(\d+)\s*,?\s*step\s+(\d+)\b", re.IGNORECASE)
QUOTED = re.compile(r'"([^"\n]+)"|“([^”\n]+)”|`([^`\n]+)`')
MIN_QUOTE_CHARS = 20


def _norm(text: str) -> str:
    return " ".join(str(text).split())


class CiteChecker:
    """Built once per round from the Analyze report: the steps and the lines
    of measured facts the Meta LLM was shown."""

    def __init__(self, report: dict[str, Any]) -> None:
        self.steps: dict[int, int] = {}
        lines: list[str] = []
        for group in (report.get("episode_sections") or {}).get("groups") or []:
            for item in group["entries"]:
                seed = int(item["seed"])
                self.steps[seed] = max(self.steps.get(seed, 0), int(item["steps"]))
                lines += item["measured"]
        lines += ((report.get("frame_evidence") or {}).get("text") or "").splitlines()
        self.lines = [n for n in (_norm(line) for line in lines) if n]
        self.counts: Counter = Counter()

    def citations(self, text: str) -> list[dict[str, Any]]:
        out = []
        for match in STEP_CITE.finditer(text or ""):
            seed, step = int(match.group(1)), int(match.group(2))
            out.append({"cite": match.group(0), "kind": "step",
                        "exists": 1 <= step <= self.steps.get(seed, 0)})
        for match in QUOTED.finditer(text or ""):
            quote = _norm(next(g for g in match.groups() if g is not None))
            if len(quote) < MIN_QUOTE_CHARS:
                continue
            out.append({"cite": quote[:120], "kind": "line", "exists": any(quote in line for line in self.lines)})
        return out

    def check(self, edit: dict[str, Any], facts: dict[str, Any] | None) -> dict[str, Any]:
        """verdict: "n/a" (not a Meta LLM edit, or no goal or rule claim),
        "not checked" (no claims to read), "cited", or "uncited"."""
        if edit.get("source", "meta") != "meta":
            return {"verdict": "n/a", "summary": "n/a (rule-based edit)"}
        if facts is None or facts.get("verdict") == "n/a":
            return {"verdict": "n/a", "summary": "n/a (nothing asserted)"}
        if not facts.get("claims") and "could not be extracted" in str(facts.get("summary")):
            self.counts["not checked"] += 1
            return {"verdict": "not checked", "summary": "not checked (claims could not be extracted)"}
        kinds = {c.get("kind") for c in facts.get("claims") or [] if c.get("kind") in GOAL_RULE_KINDS}
        if facts.get("goal_claims"):  # #24: a goal state is a stated goal, also when it is the only claim
            kinds.add("goal_state")
        kinds = sorted(kinds)
        if not kinds:
            return {"verdict": "n/a", "summary": "n/a (no goal or rule claim)"}
        cites = self.citations(str(edit.get("rationale") or ""))
        found = [c for c in cites if c["exists"]]
        self.counts["cited" if found else "uncited"] += 1
        if found:
            return {"verdict": "cited", "kinds": kinds, "citations": cites,
                    "summary": f"cites {len(found)} measured fact(s): " + "; ".join(c["cite"] for c in found[:3])}
        missing = [c["cite"] for c in cites]
        reason = ("uncited_claim: states a game goal or rule and cites no measured fact"
                  + (f" (cited but not in the measured facts: {'; '.join(missing[:3])})" if missing else ""))
        return {"verdict": "uncited", "kinds": kinds, "citations": cites, "summary": reason, "reason": reason}

    def info(self) -> dict[str, Any]:
        return {"seeds": dict(sorted(self.steps.items())), "measured_lines": len(self.lines),
                **{k: self.counts[k] for k in ("cited", "uncited", "not checked")}}
