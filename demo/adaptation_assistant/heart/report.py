"""Export the audit: JSON record, rubric CSV, Markdown report, printable HTML."""

from __future__ import annotations

import io
import json
from datetime import datetime
from html import escape

import pandas as pd

from .engine import RiskProfile, RubricFinding, comparison_rows, to_dict
from .repair import ItemRevision, ToolRecommendation

DISCLAIMER = (
    "机器提出的分数是**草案**，须由专家确认；未确认项在报告中标注为 pending。"
    "ERS 为证据缺口的指示性读数，不是通过/不通过阈值，也不构成对 benchmark 的认证。"
)


def audit_record(session: dict,
                 findings: list[RubricFinding],
                 profile: RiskProfile,
                 tools: list[ToolRecommendation],
                 plan: list[dict],
                 revisions: list[ItemRevision]) -> dict:
    return {
        "audit_id": session["id"],
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "material": {
            "title": session["material_title"],
            "origin": session["origin"],
            "language": session.get("lang", "en"),
            "item_source": session.get("item_source"),
        },
        "expert": session.get("expert", ""),
        "risk_profile": {
            "ers": profile.ers,
            "band": profile.band,
            "layer_risk": profile.layer_risk,
            "rubrics_scored": profile.scored,
            "rubrics_without_evidence": profile.unevidenced,
            "rubrics_expert_confirmed": profile.confirmed,
            "triggered": profile.triggered,
        },
        "rubrics": [to_dict(f) for f in findings],
        "recommended_tools": [
            {
                "tool_id": t.tool_id, "name_en": t.name_en, "name_zh": t.name_zh,
                "covers": t.covers, "core_practice": t.core_practice,
                "automatable": t.automatable, "needs_human": t.needs_human,
                "limitations": t.limitations,
                "assigned_in_codebook": t.assigned_in_codebook,
            } for t in tools
        ],
        "revision_plan": plan,
        "item_revisions": [
            {"source": r.source_path, "original": r.original, "revised": r.revised,
             "added_fields": [{"field": f, "rubric": c, "tool": t} for f, c, t in r.added_fields]}
            for r in revisions
        ],
        "version_log": session.get("versions", []),
        "disclaimer": DISCLAIMER,
    }


def rubric_csv(findings: list[RubricFinding]) -> str:
    rows = comparison_rows(findings)
    for row, finding in zip(rows, findings):
        row["expert"] = finding.expert_name
        row["rationale"] = finding.rationale
        row["evidence_quotes"] = " || ".join(e.quote for e in finding.evidence[:3])
    buf = io.StringIO()
    pd.DataFrame(rows).to_csv(buf, index=False)
    return buf.getvalue()


def markdown_report(record: dict) -> str:
    m, rp = record["material"], record["risk_profile"]
    out = [
        f"# HeartLAB 审计报告 — {m['title']}",
        "",
        f"- 审计 ID：`{record['audit_id']}`",
        f"- 生成时间：{record['generated_at']}",
        f"- 材料来源：{m['origin']}" + (f"（题项样本：{m['item_source']}）" if m.get("item_source") else ""),
        f"- 专家：{record['expert'] or '（未填写）'}",
        "",
        "## 1. 风险概览",
        "",
        f"- ERS（证据缺口指示值，0-100，越高缺口越大）：**{rp['ers']}** — {rp['band']}",
        f"- 已确认 rubric：{rp['rubrics_expert_confirmed']}/14；材料中无证据：{rp['rubrics_without_evidence']}",
        f"- 触发修订的 rubric：{', '.join(rp['triggered']) or '无'}",
        "",
        "| 层 | 层内风险 |", "|---|---|",
    ]
    for layer, value in rp["layer_risk"].items():
        out.append(f"| {layer} | {value} |")

    out += ["", "## 2. 逐项审计与证据", ""]
    for r in record["rubrics"]:
        score = "—" if r["final_score"] is None else r["final_score"]
        out.append(f"### {r['code']} {r['name_en']} / {r['name_zh']}  ·  得分 {score}"
                   f"（机器建议 {'—' if r['proposed'] is None else r['proposed']}，"
                   f"专家：{r['decision']}）")
        out.append(f"- 关键问题：{r['key_question']}")
        out.append(f"- 命中锚点：{r['anchor_text']}")
        if r["note"]:
            out.append(f"- 备注：{r['note']}")
        for e in r["evidence"][:4]:
            out.append(f"  - 证据〔{e['cue']}·{e['section']}·字符 {e['start']}-{e['end']}〕：“{e['quote']}”")
        for e in r["counter_evidence"][:2]:
            out.append(f"  - 反向证据〔{e['cue']}〕：“{e['quote']}”")
        if r["rationale"]:
            out.append(f"- 专家理由（{r['expert_name'] or '未署名'}）：{r['rationale']}")
        out.append("")

    out += ["## 3. 推荐修订工具（HeartLAB Workbox）", ""]
    for t in record["recommended_tools"]:
        mark = "（元评审已指派）" if t["assigned_in_codebook"] else ""
        out.append(f"- **{t['tool_id']} {t['name_en']} / {t['name_zh']}**{mark} → 覆盖 "
                   f"{', '.join(t['covers']) or '—'}")
        out.append(f"  - 核心做法：{t['core_practice']}")
        out.append(f"  - 可自动化：{t['automatable']}")
        out.append(f"  - 需人工：{t['needs_human']}")
    out.append("")

    out += ["## 4. 修订方案", "", "| Rubric | 现状 | 目标锚点 | 工具 | 题项改动 |", "|---|---|---|---|---|"]
    for p in record["revision_plan"]:
        out.append(f"| {p['code']} {p['rubric']} | {p['current']} | {p['target_anchor']} | "
                   f"{', '.join(p['tools'])} | {p['item_change']} |")

    if record["item_revisions"]:
        out += ["", "## 5. 题项改编对照（原始 → 改编草案）", ""]
        for i, rev in enumerate(record["item_revisions"], 1):
            out.append(f"### 题项 {i}（来源：{rev['source']}）")
            out.append("**原始**\n\n```json\n" +
                       json.dumps(rev["original"], ensure_ascii=False, indent=2) + "\n```")
            out.append("**改编草案**\n\n```json\n" +
                       json.dumps(rev["revised"], ensure_ascii=False, indent=2) + "\n```")
            out.append("新增字段：" + ", ".join(
                f"`{a['field']}`（{a['rubric']} → {a['tool']}）" for a in rev["added_fields"]) or "—")
            out.append("")

    out += ["", "## 6. 版本记录", "", "| 时间 | 操作者 | 动作 | 详情 |", "|---|---|---|---|"]
    for v in record["version_log"]:
        out.append(f"| {v['ts']} | {v.get('actor','')} | {v['action']} | {v.get('detail','')} |")

    out += ["", "---", "", record["disclaimer"]]
    return "\n".join(out)


def html_report(record: dict) -> str:
    """Self-contained printable HTML (browser 'Print to PDF' gives the PDF export)."""
    md = markdown_report(record)
    body = []
    in_code = False
    for line in md.split("\n"):
        if line.startswith("```"):
            body.append("<pre>" if not in_code else "</pre>")
            in_code = not in_code
            continue
        if in_code:
            body.append(escape(line))
            continue
        if line.startswith("### "):
            body.append(f"<h3>{escape(line[4:])}</h3>")
        elif line.startswith("## "):
            body.append(f"<h2>{escape(line[3:])}</h2>")
        elif line.startswith("# "):
            body.append(f"<h1>{escape(line[2:])}</h1>")
        elif line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if all(set(c) <= set("-: ") for c in cells):
                continue
            tag = "td"
            body.append("<table_row>" + "".join(f"<{tag}>{escape(c)}</{tag}>" for c in cells)
                        + "</table_row>")
        elif line.strip():
            body.append(f"<p>{escape(line)}</p>")
    html_body = "\n".join(body)
    # stitch consecutive rows into tables
    html_body = html_body.replace("</table_row>\n<table_row>", "</tr>\n<tr>")
    html_body = html_body.replace("<table_row>", "<table><tr>").replace("</table_row>", "</tr></table>")

    return f"""<!doctype html>
<html lang="zh"><head><meta charset="utf-8">
<title>HeartLAB 审计报告 — {escape(record['material']['title'])}</title>
<style>
 body {{ font-family: -apple-system, "PingFang SC", "Segoe UI", sans-serif;
        max-width: 900px; margin: 40px auto; line-height: 1.6; color: #1a1a1a; padding: 0 20px; }}
 h1 {{ border-bottom: 3px solid #b03a2e; padding-bottom: 8px; }}
 h2 {{ margin-top: 32px; color: #b03a2e; }}
 table {{ border-collapse: collapse; width: 100%; margin: 12px 0; font-size: 14px; }}
 td {{ border: 1px solid #ddd; padding: 6px 10px; vertical-align: top; }}
 tr:first-child td {{ background: #f5f5f5; font-weight: 600; }}
 pre {{ background: #f7f7f7; padding: 12px; overflow-x: auto; font-size: 12px; border-radius: 6px; }}
 p {{ margin: 6px 0; }}
 @media print {{ body {{ margin: 0; }} h2 {{ page-break-after: avoid; }} }}
</style></head><body>
{html_body}
</body></html>"""


def json_export(record: dict) -> str:
    return json.dumps(record, ensure_ascii=False, indent=2)
