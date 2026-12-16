"""Issue #22, step 2: Fix D on #20's and #16's saved runs (no new play).

    python -m analysis.issue22_step2

From the fixtures (scorer/fixtures22: #20's ft09-v6c; scorer/fixtures17:
#16's ft09-v4), unpacked into temporary directories, so the run directories
are only read. Writes to results/issue22/ the four Meta inputs of the
offline replay test, as the replay job rebuilds them on the node:

- input 1, #16's round 5 (parent v4, after seed 5's clear):
  meta_input_ft09v4_round5_C.txt (#20's build, Fix B + C1 + C2; the same
  bytes as results/issue20/meta_input_ft09_round5_fixc.txt) and
  meta_input_ft09v4_round5_D.txt (C + Fix D);
- input 2, #20's round 3 (parent v2, the round that wrote v3):
  meta_input_ft09v6c_round3_C.txt (the input #20 sent, 48,640 chars) and
  meta_input_ft09v6c_round3_D.txt;

and step2.json: D1's lines for both inputs, the two fixed texts, what D2a
puts under its header, and the sizes and SHA-1 of the four inputs.
"""

from __future__ import annotations

import hashlib
import json
import os

from evolve import fix_d, frame_evidence
from scorer.tests17 import unpack
from scorer.tests20 import text
from scorer.tests22 import CONFIG, CONFIG20, build_input, section_of, unpack20
from scorer.tests17 import saved

OUT = "results/issue22"
INPUTS = {"ft09v4_round5": "#16's round 5 (parent v4; seed 5 cleared in round 4)",
          "ft09v6c_round3": "#20's round 3 (parent v2; the round that wrote v3)"}


def build_all() -> dict[str, dict[str, tuple]]:
    """{input: {"C": (report, messages, parent), "D": ...}} from the fixtures."""
    run16, archive16 = unpack("ft09")
    run20, archive20 = unpack20()
    out: dict[str, dict[str, tuple]] = {"ft09v4_round5": {}, "ft09v6c_round3": {}}
    for condition, config in (("C", CONFIG20), ("D", CONFIG)):
        out["ft09v4_round5"][condition] = build_input("ft09", run16, archive16, 5, config,
                                                      saved(run16, "analysis.json")["rejected_since_parent"])
        out["ft09v6c_round3"][condition] = build_input("ft09", run20, archive20, 3, config, section_of(run20, 3))
    return out


def sha1(value: str) -> str:
    return hashlib.sha1(value.encode("utf-8")).hexdigest()


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    built = build_all()
    result: dict = {"sources": {"ft09v4_round5": "scorer/fixtures17/ft09-v4.tgz (#16's ft09-v4)",
                                "ft09v6c_round3": "scorer/fixtures22/ft09-v6c.tgz (#20's ft09-v6c)"},
                    "configs": {"C": CONFIG20, "D": CONFIG},
                    "texts": {"region_sentence (D1c)": fix_d.REGION_SENTENCE, "review (D2b)": fix_d.REVIEW,
                              "header (D2a)": fix_d.UNVERIFIED_HEADER, "pointer (D2a)": fix_d.MOVED_TEXT,
                              "reply-format line (D2b)": fix_d.FORMAT_LINE.format()},
                    "inputs": {}}
    for name, conditions in built.items():
        report, messages, parent = conditions["D"]
        evidence = report["frame_evidence"]
        lines = []
        for region in [r for r in evidence["regions"] if r["kind"] == "regular"]:
            lines.append(next(line for line in evidence["text"].split("\n")
                              if line.startswith(f"- regular: rows {region['rows'][0]}-{region['rows'][1]}, ")))
            lines += frame_evidence.dependence_lines(next(d for d in evidence["region_dependence"]
                                                          if d["region"] == region["id"]))
        files = {}
        for condition, (_r, condition_messages, _p) in conditions.items():
            written = text(condition_messages)
            path = f"{OUT}/meta_input_{name}_{condition}.txt"
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(written)
            files[condition] = {"file": path, "chars": len(written), "sha1": sha1(written),
                                "prompt_chars": sum(len(m["content"]) for m in condition_messages)}
        result["inputs"][name] = {
            "what": INPUTS[name], "parent": parent.version, "files": files,
            "d1_lines": lines, "region_sentence_shown": evidence.get("region_sentence") == fix_d.REGION_SENTENCE,
            "d1_data": evidence["region_dependence"],
            "under_header": fix_d.unverified(parent, fix_d.reference_v0({"v0_drop_prompts": ["knowledge"]})),
        }
        print(f"{name}: parent {parent.version}; C {files['C']['chars']} chars, D {files['D']['chars']} chars")
        for line in lines:
            print("   ", line)
    with open(os.path.join(OUT, "step2.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(result, handle, indent=1, ensure_ascii=False)
    with open("results/issue20/meta_input_ft09_round5_fixc.txt", encoding="utf-8") as handle:
        same = handle.read() == open(f"{OUT}/meta_input_ft09v4_round5_C.txt", encoding="utf-8").read()
    print(f"input 1, C = #20's saved condition C file: {same}; wrote {OUT}/step2.json")


if __name__ == "__main__":
    main()
