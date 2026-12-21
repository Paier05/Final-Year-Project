"""Fix D (issue #22): what the every-step region depends on, and the harness's
own old claims marked as unverified.

#20's Fix C made the Meta LLM rank measured facts above the player's notes,
and the wrong goal came back from the measured facts themselves: part B of
the frame evidence said a region "changed on 742 of 742 steps that changed
anything", and every accepted strategy prompt then named that region as the
goal. Once written into the harness, the Meta LLM kept its own earlier text
as established. Parts, each switched on by the config's `fix_d`:

- D1 `region_dependence` (evolve/frame_evidence.py): under each regular
  region of part B, what its change depends on, and how many of its cells
  differ from the start at game overs, restarts and clears.
- D1c `region_sentence`: one fixed generic sentence (prompts/fix_d_regions.md)
  after the regular regions, only when there is one.
- D2a `harness_labels`: in the CURRENT HARNESS section, every prompt, step and
  skill not in the seed v0 is shown under UNVERIFIED_HEADER; its place keeps a
  pointer (MOVED_TEXT), so names, order and step numbers stay where they were.
- D2b `claims_review`: a fixed paragraph (prompts/fix_d_review.md) after C1's
  in the Meta LLM's system prompt, and a "claims_review" field in the reply.
- D2c (with `claims_review`): after Propose, a claim the reply marks fix or
  delete whose quoted text is still in the child harness (substring, spaces
  normalised) gets one retry message per round; still there after it:
  `stale_claim_kept`. A reply without the field: `no_claims_review`. Both go
  to rejected_edits.jsonl. No edit is dropped.

Deterministic, no model call besides the one retry, no game knowledge: the
texts are fixed, the rest is counted from the frames and the harness text.
"""

from __future__ import annotations

import os
from typing import Any, Callable

from evolve.edits import Workspace, apply_edit, normalise
from evolve.harness import CORE_PROMPTS, Harness

PROMPTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts")


def _read(name: str) -> str:
    with open(os.path.join(PROMPTS_DIR, name), encoding="utf-8") as handle:
        return handle.read().strip()


REGION_SENTENCE = _read("fix_d_regions.md")   # D1c
REVIEW = _read("fix_d_review.md")             # D2b
UNVERIFIED_HEADER = "### Written by earlier Meta LLM rounds (unverified guesses, not measured)"
MOVED_TEXT = '(shown below, under "Written by earlier Meta LLM rounds")'
# D2b: the one line the reply format gets (inside META_SYSTEM's JSON example).
FORMAT_LINE = (' "claims_review": [{{"claim": "<quoted exactly>", "decision": "keep" | "fix" | "delete", '
               '"fact": "<the measured fact that decides it>"}}],\n')
DECISIONS = ("keep", "fix", "delete")
FLAGS = ("region_dependence", "region_sentence", "harness_labels", "claims_review")


def flags(cfg: dict[str, Any]) -> dict[str, bool]:
    fix = cfg.get("fix_d") or {}
    return {key: bool(fix.get(key)) for key in FLAGS}


# ---------------------------------------------------------------------------
# D2a: the CURRENT HARNESS section
# ---------------------------------------------------------------------------

_REFERENCE: dict[tuple[str, ...], Harness] = {}


def reference_v0(cfg: dict[str, Any]) -> Harness:
    """The seed v0 (evolve/seed_v0.py with the config's dropped prompts): what
    "in v0" means, whatever harness the run started from (Run B starts from
    #16's v4, whose Meta-written text must be marked too)."""
    from evolve.seed_v0 import build_v0

    drop = tuple(cfg.get("v0_drop_prompts") or ())
    key = (drop, cfg.get("v0_task"))  # #23: v0's task sentence
    if key not in _REFERENCE:
        _REFERENCE[key] = build_v0(drop, cfg.get("v0_task"))
    return _REFERENCE[key]


def unverified(parent: Harness, reference: Harness) -> dict[str, Any]:
    """What of `parent` is not in `reference`: prompt keys, step numbers
    (1-based, the current numbering) and skill names."""
    steps = {s.strip() for s in reference.steps}
    return {
        "prompts": [k for k, t in parent.prompts.items() if (reference.prompts.get(k) or "").strip() != t.strip()],
        "steps": [i for i, s in enumerate(parent.steps, start=1) if s.strip() not in steps],
        "skills": [n for n, s in sorted(parent.skills.items())
                   if (reference.skills.get(n) or "").strip() != s.strip()],
    }


def _prompt_head(key: str) -> str:
    return f'--- prompt "{key}"{" (core)" if key in CORE_PROMPTS else ""} ---'


def harness_section(parent: Harness, reference: Harness | None) -> str:
    """PROMPTS, STEPS and SKILLS as the Meta LLM reads them. Without a
    reference (D2a off) or with nothing new, exactly #20's text; otherwise
    each new item keeps its place with MOVED_TEXT, and its text follows
    under UNVERIFIED_HEADER, in the same order."""
    moved = unverified(parent, reference) if reference is not None else {"prompts": [], "steps": [], "skills": []}
    prompts = "\n\n".join(f"{_prompt_head(k)}\n{MOVED_TEXT if k in moved['prompts'] else t}"
                          for k, t in parent.prompts.items())
    steps = "\n".join(f"{i}. {MOVED_TEXT if i in moved['steps'] else s}" for i, s in enumerate(parent.steps, start=1))
    skills = "\n\n".join(f"--- skill {n} ---\n{MOVED_TEXT if n in moved['skills'] else s.rstrip()}"
                         for n, s in sorted(parent.skills.items()))
    text = f"PROMPTS\n{prompts}\n\nSTEPS\n{steps}\n\nSKILLS\n{skills or '(none)'}"
    items = ([f"{_prompt_head(k)}\n{parent.prompts[k]}" for k in moved["prompts"]]
             + [f"--- step {i} ---\n{parent.steps[i - 1]}" for i in moved["steps"]]
             + [f"--- skill {n} ---\n{parent.skills[n].rstrip()}" for n in moved["skills"]])
    if items:
        text += "\n\n" + UNVERIFIED_HEADER + "\n\n" + "\n\n".join(items)
    return text


# ---------------------------------------------------------------------------
# D2c: the claims review
# ---------------------------------------------------------------------------


def _norm(text: Any) -> str:
    return " ".join(str(text or "").split())


def read_review(payload: dict[str, Any] | None) -> dict[str, Any]:
    """The reply's claims_review, normalised: {"present", "problem", "items"}.
    A field that is missing or not a list counts as missing."""
    if not isinstance(payload, dict) or "claims_review" not in payload:
        return {"present": False, "problem": "no claims_review field", "items": []}
    raw = payload["claims_review"]
    if not isinstance(raw, list):
        return {"present": False, "problem": f"claims_review is a {type(raw).__name__}, not a list", "items": []}
    items = []
    for entry in raw:
        if isinstance(entry, str):
            entry = {"claim": entry}
        if not isinstance(entry, dict):
            continue
        claim = entry.get("claim", entry.get("quote", entry.get("text")))
        decision = _norm(entry.get("decision", entry.get("verdict"))).lower()
        decision = next((d for d in DECISIONS if decision.startswith(d)), decision or "missing")
        items.append({"claim": str(claim or ""), "decision": decision,
                      "fact": str(entry.get("fact", entry.get("measured_fact", entry.get("evidence"))) or "")})
    return {"present": True, "problem": None, "items": items}


def texts(harness: Harness) -> list[str]:
    """Every text of a harness a claim can be quoted from."""
    return list(harness.prompts.values()) + list(harness.steps) + list(harness.skills.values())


def child_of(parent: Harness, edits: list[dict[str, Any]]) -> Harness:
    """The parent with the proposed edits applied in order, before Validate;
    an edit that does not apply is skipped (Validate drops it anyway)."""
    ws = Workspace.from_parent(parent, "d2c", 0)
    for edit in edits:
        try:
            apply_edit(ws, normalise(edit, str((edit or {}).get("source") or "meta")))
        except Exception:  # noqa: BLE001 - a malformed edit is Validate's to report
            continue
    return ws.harness


def check(items: list[dict[str, Any]], parent: Harness, child: Harness) -> list[dict[str, Any]]:
    """Each fix/delete claim: is its quoted text in the parent, in the child."""
    before = [_norm(t) for t in texts(parent)]
    after = [_norm(t) for t in texts(child)]
    out = []
    for item in items:
        if item["decision"] not in ("fix", "delete"):
            continue
        quote = _norm(item["claim"])
        out.append({**item, "in_parent": bool(quote) and any(quote in t for t in before),
                    "in_child": bool(quote) and any(quote in t for t in after)})
    return out


def retry_text(stale: list[dict[str, Any]]) -> str:
    return ("CLAIMS REVIEW: your claims_review marks these claims fix or delete, but your edits leave their "
            "text in the harness:\n"
            + "\n".join(f'- "{_norm(c["claim"])}" ({c["decision"]})' for c in stale)
            + "\nA claim you mark fix or delete must not stay in the harness after your edits. Reply again "
              "with the whole JSON object (analysis, claims_review, edits).")


def review(meta: dict[str, Any] | None, rules: list[dict[str, Any]], parent: Harness,
           call: Callable[[str], dict[str, Any]], feedback: str | None, retry: bool) -> tuple[dict[str, Any] | None,
                                                                                         dict[str, Any]]:
    """D2c for one Propose attempt: (the Meta reply that goes to Validate,
    the record). `call(feedback)` asks the Meta LLM again; `retry` is False
    once this round has used its one retry."""
    record: dict[str, Any] = {"calls": [], "retried": False, "retry_feedback": None, "first_meta": None,
                              "stale_claim_kept": [], "no_claims_review": []}

    def one(number: int, reply: dict[str, Any]) -> dict[str, Any]:
        if reply.get("parse_error"):
            item = {"call": number, "parse_error": True, "present": False, "items": [], "checked": [], "stale": []}
        else:
            read = reply.get("claims_review_read") or {"present": False, "problem": "not read", "items": []}
            checked = check(read["items"], parent, child_of(parent, rules + list(reply.get("edits") or [])))
            item = {"call": number, **read, "checked": checked, "stale": [c for c in checked if c["in_child"]]}
            if not read["present"]:
                record["no_claims_review"].append(number)
        record["calls"].append(item)
        return item

    if meta is None:
        return meta, record
    first = one(1, meta)
    stale = first["stale"]
    if stale and retry:
        message = retry_text(stale)
        record.update(retried=True, retry_feedback=message)
        again = call(f"{feedback}\n\n{message}" if feedback else message)
        second = one(2, again)
        if again.get("parse_error"):  # keep the first reply: D2c drops nothing
            record["retry_unparsed"] = True
            record["first_meta"] = None
            record["unused_retry_meta"] = again
        else:
            record["first_meta"], meta = meta, again
            keep = {_norm(i["claim"]) for i in second["items"] if i["decision"] == "keep"}
            after = [_norm(t) for t in texts(child_of(parent, rules + list(again.get("edits") or [])))]
            listed = [{**c, "in_child": True} for c in stale
                      if _norm(c["claim"]) not in keep and any(_norm(c["claim"]) in t for t in after)]
            stale = second["stale"] + [c for c in listed
                                       if _norm(c["claim"]) not in {_norm(s["claim"]) for s in second["stale"]}]
    record["stale_claim_kept"] = [{k: c[k] for k in ("claim", "decision", "fact", "in_parent")} for c in stale]
    return meta, record


def store_entries(round_index: int, version: str, attempt: dict[str, Any]) -> list[dict[str, Any]]:
    """The lines D2c adds to rejected_edits.jsonl for one attempt. Their types
    match no edit type, so the repeat check never compares an edit with them."""
    fix = attempt.get("fix_d") or {}
    number = attempt["attempt"]
    base = {"round": round_index, "version": version, "target": "claims_review", "op": None, "name": None,
            "source": "meta", "rejected_by": "fix_d: D2c", "attempt": number}
    out = [{**base, "id": f"r{round_index}-a{number}-stale{i}", "type": "stale_claim_kept", "kind": "claim",
            "content": claim["claim"], "reason": "stale_claim_kept", "decision": claim["decision"],
            "fact": claim["fact"], "in_parent": claim["in_parent"]}
           for i, claim in enumerate(fix.get("stale_claim_kept") or [], start=1)]
    out += [{**base, "id": f"r{round_index}-a{number}-c{call}-no-claims-review", "type": "no_claims_review",
             "kind": "none", "content": "", "reason": "no_claims_review", "call": call}
            for call in fix.get("no_claims_review") or []]
    return out


def round_record(attempts: list[dict[str, Any]]) -> dict[str, Any]:
    """The round's claims reviews, retries and logs, for the archive."""
    out: dict[str, Any] = {"retries": 0, "stale_claim_kept": 0, "no_claims_review": 0, "reviews": []}
    for attempt in attempts:
        fix = attempt.get("fix_d")
        if not fix:
            continue
        out["retries"] += int(bool(fix.get("retried")))
        out["stale_claim_kept"] += len(fix.get("stale_claim_kept") or [])
        out["no_claims_review"] += len(fix.get("no_claims_review") or [])
        for call in fix.get("calls") or []:
            out["reviews"].append({"attempt": attempt["attempt"], "call": call["call"],
                                   "present": call.get("present"), "items": call.get("items") or [],
                                   "checked": call.get("checked") or []})
        out.setdefault("kept", []).extend({"attempt": attempt["attempt"], **c} for c in fix.get("stale_claim_kept") or [])
    return out
