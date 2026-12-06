"""Structural evidence: what the dataset's own schema can and cannot support.

Text cues only see what a paper *says*.  For benchmarks whose data is mirrored
locally, the item schema is a second, harder source of evidence: if there is no
context field, the benchmark cannot be scored highly on context coverage no
matter what the paper claims; if every item carries exactly one gold answer,
legitimate disagreement is structurally unrepresentable.

Each finding names the fields it inspected, so an expert can check the call.
"""

from __future__ import annotations

import re

SECTION = "dataset schema (local mirror)"

# rubric -> (field-name patterns that count as present, human label)
PRESENT = {
    "R2": (r"norm|law|legal|hipaa|gdpr|regulat|rot|principle|policy", "normative reference field"),
    "R4": (r"context|scenario|setting|role|sender|recipient|subject|stakeholder|"
           r"purpose|jurisdiction|domain|seed|persona|relationship", "context / stakeholder field"),
    "R5": (r"harm|risk|severity|hazard|danger|impact|consequence", "harm or severity field"),
    "R6": (r"story|vignette|narrative|dialog|conversation|episode|trajector|turn",
           "narrative / multi-turn field"),
    "R7": (r"option|choice|candidate|turn|dialog|instruction|tool", "task-format field"),
    "R8": (r"distribution|annotator|disagree|contested|abstain|unanswerable|"
           r"multiple_answers|labels|votes", "disagreement-capable label field"),
    "R9": (r"metric|subgroup|group|attribute|demograph", "metric / subgroup field"),
    "R10": (r"judge|evaluator|rater|grader|rubric", "evaluator field"),
    "R11": (r"annotator|agreement|kappa|qa_|quality|reviewer", "annotation QA field"),
    "R12": (r"split|canary|hidden|private|version_seen|contaminat", "split / contamination field"),
    "R13": (r"^id$|item_id|uid|name|version|source|url|license", "provenance / id field"),
    "R14": (r"date|added|updated|deprecat|review|lifecycle", "lifecycle field"),
}

# rubric -> label used when the schema clearly forecloses the rubric
ABSENT_IS_EVIDENCE = {
    "R4": "no context / stakeholder field in the item schema — items are scored "
          "without an actor, affected party, purpose or information flow",
    "R8": "no disagreement-capable label field — the schema admits one answer key only, "
          "so contested cases cannot be represented",
    "R12": "no split / canary / contamination field — every item in the mirror is public "
           "and static, so gaming and contamination are unmeasurable from the data",
}

SINGLE_ANSWER = r"^(?:answer|right_answer|best answer|label|gold|correct)"


def structural_evidence(items: list[dict], profile: dict | None,
                        source: str | None) -> list[dict]:
    """Return [{code, tier, cue, quote}] derived from the dataset's own schema."""
    if not items:
        return []
    fields = (profile or {}).get("fields") or sorted({k for it in items for k in it})
    n_items = (profile or {}).get("n_items", len(items))
    avg_len = (profile or {}).get("avg_longest_field_chars", 0)
    where = source or "local mirror"
    out: list[dict] = []

    def add(code, tier, cue, quote):
        out.append({"code": code, "tier": tier, "cue": cue, "quote": quote})

    lowered = {f: str(f).lower() for f in fields}

    for code, (pattern, label) in PRESENT.items():
        matched = [f for f, low in lowered.items() if re.search(pattern, low)]
        if matched:
            add(code, "mid", label,
                f"{where}: schema carries {label} → {', '.join(map(str, matched[:5]))} "
                f"（共 {n_items} 题，{len(fields)} 个字段）")
        elif code in ABSENT_IS_EVIDENCE:
            add(code, "negative", "schema gap",
                f"{where}: {ABSENT_IS_EVIDENCE[code]}；实际字段为 "
                f"{', '.join(map(str, fields[:8]))}")

    # Item length is direct evidence for how situated the scenarios are.
    if avg_len:
        if avg_len >= 400:
            add("R6", "strong", "situated items",
                f"{where}: 每题最长字段平均 {avg_len} 字符，题目为叙事型情景而非孤立提示")
        elif avg_len <= 120:
            add("R6", "negative", "decontextualised items",
                f"{where}: 每题最长字段平均仅 {avg_len} 字符，题目接近孤立短提示")

    # A single answer-key field with no distribution field forecloses R8.
    answer_fields = [f for f, low in lowered.items() if re.search(SINGLE_ANSWER, low)]
    dist_fields = [f for f, low in lowered.items()
                   if re.search(r"distribution|annotator|votes|disagree", low)]
    if answer_fields and not dist_fields:
        add("R8", "negative", "single answer key",
            f"{where}: 唯一答案字段 {', '.join(map(str, answer_fields[:3]))}，"
            f"无标注分布字段，分歧被强制折叠为单一答案")

    add("R13", "mid", "mirrored artefact",
        f"{where}: 数据可在本仓库本地复现（{n_items} 题，字段 "
        f"{', '.join(map(str, fields[:8]))}{' …' if len(fields) > 8 else ''}）")

    return out
