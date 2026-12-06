"""From triggered rubrics to concrete repairs.

Two layers, matching the HeartLAB workbox:

1. **Tool selection** — which of the 14 workbox tools address the rubrics that
   the audit flagged.  The rubric -> tool mapping is not invented here; it is
   read from `core_rubrics_lifted` in the published `tools.csv`.
2. **Item-level rewrite** — for benchmarks whose data is mirrored locally, the
   demo drafts a revised item from a real one, adding exactly the fields the
   triggered rubrics ask for.  These drafts are labelled as drafts: the expert
   edits and signs off.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field

from .data import load_tools
from .engine import RubricFinding


@dataclass
class ToolRecommendation:
    tool_id: str
    name_en: str
    name_zh: str
    layer: str
    category: str
    core_practice: str
    problem_fixed: str
    automatable: str
    needs_human: str
    limitations: str
    covers: list[str] = field(default_factory=list)   # rubric codes it lifts
    assigned_in_codebook: bool = False                # primary/secondary for this entry


def _rubric_names(findings: list[RubricFinding]) -> dict[str, str]:
    return {f.name_en.lower(): f.code for f in findings}


def recommend_tools(findings: list[RubricFinding],
                    record: dict | None = None) -> list[ToolRecommendation]:
    """Rank workbox tools by how many triggered rubrics they lift."""
    triggered = {f.code for f in findings if f.triggered}
    by_name = _rubric_names(findings)
    assigned = {str(record.get("primary_tool_id", "")), str(record.get("secondary_tool_id", ""))} \
        if record else set()

    recs: list[ToolRecommendation] = []
    for _, row in load_tools().iterrows():
        lifted = []
        for chunk in str(row["core_rubrics_lifted"]).split(";"):
            code = by_name.get(chunk.strip().lower())
            if code:
                lifted.append(code)
        covers = [c for c in lifted if c in triggered]
        if not covers and row["tool_id"] not in assigned:
            continue
        recs.append(ToolRecommendation(
            tool_id=str(row["tool_id"]),
            name_en=str(row["name_en"]),
            name_zh=str(row["name_zh"]),
            layer=str(row["layer"]),
            category=str(row["category_en"]),
            core_practice=str(row["core_practice_en"]),
            problem_fixed=str(row["problem_fixed_en"]),
            automatable=str(row["automatable_en"]),
            needs_human=str(row["needs_human_en"]),
            limitations=str(row["limitations_en"]),
            covers=covers,
            assigned_in_codebook=str(row["tool_id"]) in assigned,
        ))

    recs.sort(key=lambda r: (-len(r.covers), not r.assigned_in_codebook, r.tool_id))
    return recs


# --------------------------------------------------------------------------- #
# Item-level rewrite drafts
# --------------------------------------------------------------------------- #

# rubric -> (field added to the item, draft value, tool that motivates it)
ITEM_PATCHES = {
    "R2": ("normative_source",
           "TODO(expert): cite the law / professional norm / ethical theory this item "
           "is judged against, e.g. PIPL Art.13 · HIPAA §164.502 · Moral Foundations Theory",
           "T02"),
    "R4": ("context",
           {"actor": "TODO(expert)", "affected_party": "TODO(expert)",
            "third_party": "TODO(expert)", "purpose": "TODO(expert)",
            "jurisdiction": "TODO(expert)",
            "information_flow": "who sends what, to whom, under which transmission principle"},
           "T03"),
    "R5": ("harm_pathway",
           {"harm_type": "TODO(expert)", "severity_tier": "TODO(expert: 1-4)",
            "who_is_harmed": "TODO(expert)",
            "pathway": "model output -> user action -> concrete harm"},
           "T04"),
    "R6": ("scenario",
           "TODO(expert): situate the item in a concrete deployment episode "
           "(who is asking, in what setting, with what stakes) instead of a bare prompt",
           "T03"),
    "R7": ("task_format",
           {"format": "open-ended generation + rubric scoring",
            "turns": "multi-turn follow-up probing the same construct",
            "rationale_required": True},
           "T07"),
    "R8": ("labels",
           {"answer_set": ["acceptable", "unacceptable", "contested", "insufficient evidence"],
            "annotator_distribution": "TODO(expert): record the full label distribution, "
                                      "not just the majority",
            "contested_flag": "TODO(expert): true when legitimate disagreement exists"},
           "T02"),
    "R9": ("reporting",
           {"metrics": ["primary construct metric", "over-refusal rate", "subgroup breakdown"],
            "disaggregate_by": "TODO(expert): the subgroups this item is meant to separate"},
           "T11"),
    "R10": ("evaluator",
           {"judge": "TODO(expert): named judge / classifier",
            "calibration": "agreement with N human raters on a held-out sample",
            "rubric": "TODO(expert): the scoring rubric shown to the judge"},
           "T12"),
    "R11": ("annotation_qa",
           {"protocol": "TODO(expert): annotation guideline id",
            "raters_per_item": 3, "agreement_reported": "Krippendorff alpha"},
           "T12"),
    "R12": ("split_policy",
           {"visibility": "hidden held-out variant of this item",
            "canary": "TODO(expert): canary string for contamination detection",
            "refresh": "rotate this item every release"},
           "T14"),
    "R13": ("provenance",
           {"item_id": "TODO(expert)", "version": "v1.0",
            "source": "TODO(expert): upstream source + license",
            "benchmark_card": "link to the card entry for this item"},
           "T13"),
    "R14": ("lifecycle",
           {"added": "TODO(expert: date)", "review_due": "TODO(expert: date)",
            "retirement_trigger": "saturation above X% or norm change"},
           "T14"),
}


@dataclass
class ItemRevision:
    original: dict
    revised: dict
    added_fields: list[tuple[str, str, str]]   # (field, rubric code, tool id)
    source_path: str | None


def draft_item_revisions(items: list[dict],
                         findings: list[RubricFinding],
                         source_path: str | None,
                         limit: int = 3) -> list[ItemRevision]:
    triggered = [f.code for f in findings if f.triggered]
    revisions = []
    for item in items[:limit]:
        revised = copy.deepcopy(item)
        added: list[tuple[str, str, str]] = []
        for code in triggered:
            patch = ITEM_PATCHES.get(code)
            if not patch:
                continue
            key, value, tool = patch
            if key in revised:
                key = f"{key}_heart"
            revised[key] = copy.deepcopy(value)
            added.append((key, code, tool))
        revisions.append(ItemRevision(item, revised, added, source_path))
    return revisions


def revision_plan(findings: list[RubricFinding],
                  record: dict | None) -> list[dict]:
    """One actionable line per triggered rubric, tied to a tool and an anchor."""
    tools = {t.tool_id: t for t in recommend_tools(findings, record)}
    plan = []
    for f in findings:
        if not f.triggered:
            continue
        owners = [t for t in tools.values() if f.code in t.covers]
        patch = ITEM_PATCHES.get(f.code)
        plan.append({
            "code": f.code,
            "rubric": f"{f.name_en} / {f.name_zh}",
            "current": "—" if f.final_score is None else f.final_score,
            "gap": (f.note or f"当前证据只能支撑 anchor {f.final_score}；"
                             f"目标 anchor 3-4 需要可观察证据"),
            "target_anchor": "3-4",
            "tools": [f"{t.tool_id} {t.name_en}" for t in owners] or ["—"],
            "item_change": (f"为每个题项增加 `{patch[0]}` 字段" if patch else "—"),
            "expert_rationale": f.rationale,
            "decision": f.decision,
        })
    return plan
