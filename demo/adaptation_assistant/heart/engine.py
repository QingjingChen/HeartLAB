"""The audit engine: evidence extraction -> anchor scoring -> risk profile.

Design constraint carried over from the paper: the machine never certifies a
benchmark.  It proposes an anchor score, and it must show the span of text that
made it propose that score.  Where no evidence is found, the engine says
"evidence not found in the supplied material" rather than inventing a number,
and the expert decides whether that is a genuine gap or a gap in the material.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict

from . import rubrics as R
from .data import Material, corpus_percentile, load_rubrics
from .profiler import SECTION as PROFILER_SECTION

CONTEXT_CHARS = 90


@dataclass
class Evidence:
    cue: str
    tier: str
    quote: str
    section: str
    start: int
    end: int


@dataclass
class RubricFinding:
    code: str
    name_en: str
    name_zh: str
    layer: str
    key_question: str
    proposed: int | None          # None = no evidence found in the material
    tier: str | None
    anchor_text: str
    evidence: list[Evidence] = field(default_factory=list)
    counter_evidence: list[Evidence] = field(default_factory=list)
    confidence: str = "low"
    corpus_mean: float = 0.0
    note: str = ""

    # expert layer
    decision: str = "pending"     # pending | accepted | modified | rejected
    expert_score: int | None = None
    rationale: str = ""
    expert_name: str = ""

    @property
    def final_score(self) -> int | None:
        if self.decision == "modified" and self.expert_score is not None:
            return self.expert_score
        if self.decision == "rejected":
            return None
        return self.proposed

    @property
    def triggered(self) -> bool:
        """A rubric counts as triggered when the material cannot support it."""
        score = self.final_score
        return score is None or score <= 2


def _anchor_for(row, tier: str | None, score: int | None) -> str:
    if score is None:
        return str(row["anchor_0_en"])
    if score >= 5:
        return str(row["anchor_5_en"])
    if score >= 3:
        return str(row["anchor_3_4_en"])
    if score >= 1:
        return str(row["anchor_1_2_en"])
    return str(row["anchor_0_en"])


def _scan(text: str, material: Material, patterns) -> list[Evidence]:
    found: list[Evidence] = []
    seen: set[tuple[str, int]] = set()
    for tier, cue_list in patterns.items():
        for label, pattern in cue_list:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                key = (label, match.start() // 40)
                if key in seen:
                    continue
                seen.add(key)
                section = material.section_at(match.start())
                if section in material.no_scan:
                    continue
                left = max(0, match.start() - CONTEXT_CHARS)
                right = min(len(text), match.end() + CONTEXT_CHARS)
                quote = text[left:right].replace("\n", " ").strip()
                found.append(Evidence(
                    cue=label,
                    tier=tier,
                    quote=quote,
                    section=section,
                    start=match.start(),
                    end=match.end(),
                ))
                if len([e for e in found if e.cue == label]) >= 3:
                    break
    return found


def audit_rubric(code: str, material: Material) -> RubricFinding:
    row = load_rubrics().set_index("code").loc[code]
    hits = _scan(material.text, material, R.CUES[code])
    hits += [
        Evidence(cue=s["cue"], tier=s["tier"], quote=s["quote"],
                 section=PROFILER_SECTION, start=-1, end=-1)
        for s in material.structural if s["code"] == code
    ]

    positives = [e for e in hits if e.tier in ("strong", "mid", "weak")]
    negatives = [e for e in hits if e.tier == "negative"]

    tier = None
    for candidate in ("strong", "mid", "weak"):
        if any(e.tier == candidate for e in positives):
            tier = candidate
            break

    if tier is None:
        proposed = None
        note = ("材料中未找到该项的可观察证据 / no observable evidence in the supplied "
                "material — 这是证据缺口，不等同于该 benchmark 一定不具备该属性")
        confidence = "low"
    else:
        proposed = R.TIER_SCORE[tier]
        distinct_strong = {e.cue for e in positives if e.tier == "strong"}
        if tier == "strong" and len(distinct_strong) >= R.STRONG_CUES_FOR_FIVE:
            proposed = 5
        proposed = max(0, proposed - len(negatives))
        note = ""
        if negatives:
            note = f"反向证据 {len(negatives)} 条已下调该项建议分 / downgraded by counter-evidence"
        strong_n = len(distinct_strong)
        if strong_n >= 2:
            confidence = "high"
        elif tier in ("strong", "mid"):
            confidence = "medium"
        else:
            confidence = "low"

    return RubricFinding(
        code=code,
        name_en=str(row["name_en"]),
        name_zh=str(row["name_zh"]),
        layer=str(row["layer"]),
        key_question=str(row["key_question_en"]),
        proposed=proposed,
        tier=tier,
        anchor_text=_anchor_for(row, tier, proposed),
        evidence=positives,
        counter_evidence=negatives,
        confidence=confidence,
        corpus_mean=float(row["mean"]),
        note=note,
    )


def audit(material: Material) -> list[RubricFinding]:
    return [audit_rubric(code, material) for code in load_rubrics()["code"]]


# --------------------------------------------------------------------------- #
# Risk profile
# --------------------------------------------------------------------------- #

@dataclass
class RiskProfile:
    ers: float                       # 0-100, higher = more unmet evidence
    layer_risk: dict[str, float]
    scored: int
    unevidenced: int
    confirmed: int
    triggered: list[str]

    @property
    def band(self) -> str:
        """Descriptive band only. HeartLAB does not certify benchmarks, so this is
        deliberately phrased as a reading of the evidence, not a pass/fail."""
        if self.ers >= 70:
            return "证据缺口广泛 / wide evidence gap"
        if self.ers >= 45:
            return "多处需补证 / several gaps to close"
        return "证据相对完整 / relatively well evidenced"


def risk_profile(findings: list[RubricFinding],
                 weights: dict[str, float] | None = None) -> RiskProfile:
    weights = weights or R.LAYER_WEIGHTS
    layer_risk: dict[str, float] = {}
    for layer in weights:
        rows = [f for f in findings if f.layer == layer]
        if not rows:
            layer_risk[layer] = 0.0
            continue
        # An unevidenced rubric carries full risk: nothing supports the claim.
        risks = [1.0 if f.final_score is None else (5 - f.final_score) / 5 for f in rows]
        layer_risk[layer] = 100.0 * sum(risks) / len(risks)

    total_weight = sum(weights.values()) or 1.0
    ers = sum(layer_risk[l] * w for l, w in weights.items()) / total_weight

    return RiskProfile(
        ers=round(ers, 1),
        layer_risk={k: round(v, 1) for k, v in layer_risk.items()},
        scored=sum(1 for f in findings if f.final_score is not None),
        unevidenced=sum(1 for f in findings if f.final_score is None),
        confirmed=sum(1 for f in findings if f.decision != "pending"),
        triggered=[f.code for f in findings if f.triggered],
    )


def comparison_rows(findings: list[RubricFinding]) -> list[dict]:
    """Per-rubric table, including where the score sits in the 103-paper corpus."""
    rows = []
    for f in findings:
        score = f.final_score
        rows.append({
            "code": f.code,
            "rubric": f"{f.name_en} / {f.name_zh}",
            "layer": f.layer,
            "proposed": "—" if f.proposed is None else f.proposed,
            "final": "—" if score is None else score,
            "decision": f.decision,
            "confidence": f.confidence,
            "evidence_n": len(f.evidence),
            "corpus_mean": f.corpus_mean,
            "corpus_pct": (None if score is None
                           else round(corpus_percentile(f.code, score), 1)),
        })
    return rows


def to_dict(finding: RubricFinding) -> dict:
    data = asdict(finding)
    data["final_score"] = finding.final_score
    data["triggered"] = finding.triggered
    return data
