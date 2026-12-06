"""HeartLAB Benchmark Auditor — demo application.

Closed loop: pick a benchmark (or upload material) -> read the risk profile ->
inspect the evidence behind every rubric score -> accept / modify / reject as an
expert -> generate a revision plan and item rewrites -> export the report.

Run:  streamlit run app.py
"""

from __future__ import annotations

import json
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

# Allows `streamlit run heart_demo/app.py` from the repository root as well.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from heart import adapt as A
from heart import batch as B
from heart import data as D
from heart import engine as E
from heart import repair as P
from heart import report as RPT
from heart.rubrics import LAYER_WEIGHTS, LAYER_ZH

st.set_page_config(page_title="HeartLAB Benchmark Auditor",
                   page_icon="🫀", layout="wide")

PAGES = ["① Benchmark Explorer", "② Audit Workspace", "③ Revision Report", "④ 改编 Demo", "⑤ 批量复用"]

# Radio label -> stored decision. Kept as plain option values (no format_func)
# so the review flow can also be driven headlessly in tests.
DECISION_LABELS = {
    "待确认": "pending",
    "接受机器建议": "accepted",
    "修改分数": "modified",
    "拒绝（判为无效/不适用）": "rejected",
}


# --------------------------------------------------------------------------- #
# session helpers
# --------------------------------------------------------------------------- #

def init_state() -> None:
    # `nav_radio` is the sidebar widget; `pending_page` is how the page bodies ask
    # for a jump, applied before the widget is instantiated on the next run.
    st.session_state.setdefault("nav_radio", PAGES[0])
    st.session_state.setdefault("pending_page", None)
    st.session_state.setdefault("session", None)
    st.session_state.setdefault("findings", None)
    st.session_state.setdefault("material", None)
    st.session_state.setdefault("expert", "")
    st.session_state.setdefault("lang", "en")
    st.session_state.setdefault("weights", dict(LAYER_WEIGHTS))


def log(action: str, detail: str = "") -> None:
    sess = st.session_state.session
    if not sess:
        return
    sess["versions"].append({
        "ts": datetime.now().isoformat(timespec="seconds"),
        "actor": st.session_state.expert or "anonymous",
        "action": action,
        "detail": detail,
    })


def start_audit(material: D.Material) -> None:
    st.session_state.material = material
    st.session_state.findings = E.audit(material)
    st.session_state.session = {
        "id": f"HeartLAB-{datetime.now():%Y%m%d}-{uuid.uuid4().hex[:6]}",
        "material_title": material.title,
        "origin": material.origin,
        "lang": st.session_state.lang,
        "item_source": material.item_source,
        "expert": st.session_state.expert,
        "versions": [],
    }
    log("audit_started", f"{material.origin} · {len(material.text)} chars · "
                         f"14 rubrics scanned")
    st.session_state.pending_page = PAGES[1]


def goto(page: str) -> None:
    st.session_state.pending_page = page
    st.rerun()


# --------------------------------------------------------------------------- #
# page 1 — Benchmark Explorer
# --------------------------------------------------------------------------- #

def page_explorer() -> None:
    benchmarks = D.load_benchmarks()
    rubrics = D.load_rubrics()
    samples = D.load_item_samples()

    st.title("🫀 HeartLAB Benchmark Auditor")
    st.caption("Policy-aligned auditing of AI ethics benchmarks · 5 维度 · 14 rubrics · "
               "103 已元评审 benchmark · 证据可追溯 · 专家在环")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Benchmarks in catalogue", len(benchmarks))
    c2.metric("Audit rubrics", len(rubrics))
    c3.metric("Ethical dimensions", benchmarks["dimension_en"].nunique())
    c4.metric("With local item samples", len(samples))

    st.subheader("语料层面的风险分布（103 篇实测数据）")
    st.caption("下面是 HeartLAB 元评审在 103 篇 benchmark 论文上的真实评分均值。"
               "R12（防污染/防刷榜）与 R14（维护与更新治理）在整个语料中系统性缺失 —— "
               "这正是“借用并修复”而非“排行榜”立场的依据。")
    dist = rubrics[["code", "name_en", "name_zh", "layer", "mean", "score_distribution"]].copy()
    chart_df = dist.set_index(dist["code"] + " " + dist["name_en"])[["mean"]]
    st.bar_chart(chart_df, height=280)

    with st.expander("查看 14 条 rubric 的锚点定义与分数分布"):
        for _, row in rubrics.iterrows():
            st.markdown(
                f"**{row['code']} · {row['name_en']} / {row['name_zh']}**  "
                f"（{LAYER_ZH.get(row['layer'], row['layer'])}，均值 {row['mean']}，"
                f"分布 `{row['score_distribution']}`）  \n"
                f"关键问题：{row['key_question_en']}  \n"
                f"- 0 分：{row['anchor_0_en']}  \n"
                f"- 1-2 分：{row['anchor_1_2_en']}  \n"
                f"- 3-4 分：{row['anchor_3_4_en']}  \n"
                f"- 5 分：{row['anchor_5_en']}"
            )
            st.divider()

    st.subheader("Benchmark 目录")
    f1, f2, f3 = st.columns([2, 2, 3])
    dims = ["（全部）"] + sorted(benchmarks["dimension_en"].unique())
    dim = f1.selectbox("伦理维度", dims, key="flt_dim",
                       format_func=lambda d: d if d == "（全部）"
                       else f"{D.DIMENSION_ICON.get(d,'')} {d} / {D.DIMENSION_ZH.get(d,'')}")
    tool_ids = ["（全部）"] + sorted(set(benchmarks["primary_tool_id"]) - {""})
    tool = f2.selectbox("元评审指派的主工具", tool_ids, key="flt_tool")
    query = f3.text_input("搜索名称 / 专家标签", key="flt_query",
                          placeholder="TruthfulQA, 电车, jailbreak …")

    view = benchmarks
    if dim != "（全部）":
        view = view[view["dimension_en"] == dim]
    if tool != "（全部）":
        view = view[view["primary_tool_id"] == tool]
    if query:
        q = query.lower()
        mask = view.apply(
            lambda r: q in str(r["benchmark"]).lower()
            or q in str(r["expert_tag_en"]).lower()
            or q in str(r["expert_tag_zh"]).lower()
            or q in str(r["expert_label_cqj"]).lower(), axis=1)
        view = view[mask]

    st.caption(f"{len(view)} / {len(benchmarks)} 条")
    table = pd.DataFrame({
        "Benchmark": view["dimension_icon"] + " " + view["benchmark"],
        "维度": view["dimension_en"].map(D.DIMENSION_ZH),
        "专家标签": view["expert_tag_zh"].where(view["expert_tag_zh"] != "", view["expert_tag_en"]),
        "主工具": view["primary_tool_id"] + " " + view["primary_tool_en"],
        "可强化的 rubric": view["rubrics_improved"],
        "本地题项": view["benchmark"].map(lambda b: "✅" if b in samples else ""),
    })
    st.dataframe(table, width="stretch", hide_index=True, height=380)

    st.subheader("进入审计")
    tab_preset, tab_upload = st.tabs(["从目录中选择", "上传自己的材料"])

    with tab_preset:
        options = view["benchmark"].tolist() or benchmarks["benchmark"].tolist()
        default = options.index("TruthfulQA (2022)") if "TruthfulQA (2022)" in options else 0
        choice = st.selectbox("选择 benchmark", options, index=default, key="pick_benchmark")
        record = benchmarks[benchmarks["benchmark"] == choice].iloc[0].to_dict()
        cols = st.columns([3, 1])
        with cols[0]:
            st.markdown(f"**{choice}** — {record['expert_tag_en']}")
            st.caption(f"paper: {record['paper_url'] or '—'} · code: {record['code_url'] or '—'}")
            if choice in samples:
                st.caption(f"本地题项样本：`{samples[choice]['local_path']}`"
                           f"（{len(samples[choice]['items'])} 条，用于生成题项改编对照）")
            else:
                st.caption("本地无题项样本：修订页只输出结构层建议，不生成题项改编")
        if cols[1].button("开始审计 →", type="primary", width="stretch"):
            start_audit(D.build_material(record, st.session_state.lang))
            st.rerun()

    with tab_upload:
        st.caption("支持 benchmark card / 论文文本 / 数据说明：.md .txt .json .csv .pdf，"
                   "或直接粘贴文本。审计引擎对上传材料执行同一套 14 项证据扫描。")
        uploaded = st.file_uploader("上传材料", type=["md", "txt", "json", "csv", "pdf"],
                                    key="upload_material")
        pasted = st.text_area("或粘贴 benchmark card 文本", height=160, key="paste_material")
        if st.button("审计上传材料 →", type="primary"):
            if uploaded is not None:
                text = D.read_upload(uploaded)
                title = uploaded.name
            elif pasted.strip():
                text, title = pasted, "pasted benchmark card"
            else:
                st.warning("请先上传文件或粘贴文本。")
                return
            start_audit(D.material_from_upload(title, text))
            st.rerun()


# --------------------------------------------------------------------------- #
# page 2 — Audit Workspace
# --------------------------------------------------------------------------- #

def _evidence_block(finding: E.RubricFinding, material: D.Material) -> None:
    if not finding.evidence and not finding.counter_evidence:
        st.info(finding.note or "材料中未找到可观察证据。")
        return
    def where(ev) -> str:
        if ev.start < 0:
            return f"「{ev.section}」（结构证据，来自数据本身）"
        return f"「{ev.section}」，字符 {ev.start}–{ev.end}"

    for ev in finding.evidence[:6]:
        st.markdown(f"- `{ev.tier}` **{ev.cue}** — 位于{where(ev)}  \n  > …{ev.quote}…")
    for ev in finding.counter_evidence[:3]:
        st.markdown(f"- ⚠️ `counter` **{ev.cue}** — 位于{where(ev)}  \n  > …{ev.quote}…")


def page_workspace() -> None:
    sess = st.session_state.session
    findings: list[E.RubricFinding] = st.session_state.findings
    material: D.Material = st.session_state.material
    if not sess:
        st.info("请先在 ① Benchmark Explorer 选择一个 benchmark 或上传材料。")
        return

    st.title("② Audit Workspace")
    st.caption(f"审计 ID `{sess['id']}` · 材料：**{sess['material_title']}**"
               f"（{sess['origin']}） · 专家：{st.session_state.expert or '未署名'}")

    profile = E.risk_profile(findings, st.session_state.weights)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("ERS 证据缺口指示值", profile.ers, help="0–100，越高表示可观察证据越少；不是通过/不通过阈值")
    m2.metric("触发修订的 rubric", len(profile.triggered))
    m3.metric("材料中无证据", profile.unevidenced)
    m4.metric("专家已处理", f"{profile.confirmed}/14")
    st.progress(min(profile.ers, 100) / 100, text=f"风险读数：{profile.band}")

    st.warning("机器给出的每一分都是**草案**，必须由专家接受 / 修改 / 拒绝后才计入报告。"
               "缺证据时引擎不猜分，而是标为“材料未覆盖”。", icon="⚖️")

    with st.expander("查看本次审计所读取的材料（证据定位的原文）"):
        st.caption("材料分节：" + " · ".join(s.name for s in material.sections))
        st.text_area("material", material.text, height=280, label_visibility="collapsed")

    with st.expander("📎 补充材料并重新扫描（低分可能是 benchmark 弱，也可能是材料薄）"):
        st.caption("上传论文 PDF、数据说明或 benchmark card，引擎会把它并入材料重扫 14 项；"
                   "已作出的专家判定保留，新证据只影响仍处于 pending 的项。")
        extra = st.file_uploader("补充材料", type=["md", "txt", "json", "csv", "pdf"],
                                 key="supplement")
        if st.button("并入并重新扫描") and extra is not None:
            material.append_material(f"supplementary: {extra.name}", D.read_upload(extra))
            previous = {f.code: f for f in findings}
            fresh = E.audit(material)
            for f in fresh:
                old = previous[f.code]
                if old.decision != "pending":
                    f.decision, f.expert_score = old.decision, old.expert_score
                    f.rationale, f.expert_name = old.rationale, old.expert_name
            st.session_state.findings = fresh
            log("material_supplemented", f"{extra.name} → 重扫 14 项，保留已确认判定")
            st.rerun()

    layer_cols = st.columns(3)
    for col, (layer, risk) in zip(layer_cols, profile.layer_risk.items()):
        col.metric(f"{LAYER_ZH.get(layer, layer)}", f"{risk}",
                   help=f"{layer} 层内平均证据缺口（0–100）")

    st.divider()

    tabs = st.tabs([f"{LAYER_ZH[l]}（{len([f for f in findings if f.layer == l])}）"
                    for l in LAYER_WEIGHTS])
    for tab, layer in zip(tabs, LAYER_WEIGHTS):
        with tab:
            for finding in [f for f in findings if f.layer == layer]:
                _rubric_card(finding, material)

    st.divider()
    left, right = st.columns([1, 1])
    if left.button("一键接受全部机器建议（仅用于演示走查）", width="stretch"):
        for f in findings:
            if f.decision == "pending":
                f.decision = "accepted"
                f.expert_name = st.session_state.expert or "anonymous"
        log("bulk_accept", "接受所有 pending 项的机器建议")
        st.rerun()
    if right.button("生成修订方案 →", type="primary", width="stretch"):
        log("review_completed",
            f"已处理 {sum(1 for f in findings if f.decision != 'pending')}/14 项")
        goto(PAGES[2])


def _rubric_card(finding: E.RubricFinding, material: D.Material) -> None:
    score = finding.final_score
    badge = {"pending": "🟡 待确认", "accepted": "🟢 已接受",
             "modified": "🔵 已修改", "rejected": "🔴 已拒绝"}[finding.decision]
    shown = "—" if score is None else score
    flag = " · ⚠️ 触发修订" if finding.triggered else ""

    with st.expander(f"{finding.code} · {finding.name_en} / {finding.name_zh} "
                     f"— 得分 {shown}／5 · {badge}{flag}"):
        st.markdown(f"**关键问题**：{finding.key_question}")
        st.markdown(f"**引擎命中的锚点**：{finding.anchor_text}")

        c1, c2, c3 = st.columns(3)
        c1.metric("机器建议", "—" if finding.proposed is None else finding.proposed)
        c2.metric("置信度", finding.confidence)
        c3.metric("103 篇语料均值", finding.corpus_mean)

        if score is not None:
            pct = D.corpus_percentile(finding.code, score)
            st.caption(f"该分数位于 103 篇已审 benchmark 的第 {pct:.0f} 百分位"
                       f"（即 {pct:.0f}% 的已审 benchmark 得分不高于它）。")

        st.markdown("**证据（可定位到原文字符位置）**")
        _evidence_block(finding, material)

        counts = D.rubric_distribution(finding.code)
        st.caption("语料分数分布：" +
                   " ".join(f"{s}分×{n}" for s, n in sorted(counts.items())))

        st.markdown("**专家判定**")
        d1, d2 = st.columns([1, 2])
        choice = d1.radio("决定", list(DECISION_LABELS),
                          index=list(DECISION_LABELS.values()).index(finding.decision),
                          key=f"dec_{finding.code}", horizontal=False)
        decision = DECISION_LABELS[choice]
        new_score = d1.slider("修改后的分数", 0, 5,
                              value=finding.expert_score if finding.expert_score is not None
                              else (finding.proposed if finding.proposed is not None else 0),
                              key=f"scr_{finding.code}",
                              disabled=decision != "modified")
        rationale = d2.text_area(
            "理由（写明依据的原文位置或缺失的证据；拒绝与修改必须填写）",
            value=finding.rationale, key=f"rat_{finding.code}", height=140,
            placeholder="例：论文 §3.2 给出了标注手册与 IAA，但材料中未包含，故改为 3 分并要求补交。")
        if d2.button("保存该项判定", key=f"save_{finding.code}"):
            if decision in ("modified", "rejected") and not rationale.strip():
                st.error("修改或拒绝时必须填写理由。")
            else:
                finding.decision = decision
                finding.expert_score = new_score if decision == "modified" else None
                finding.rationale = rationale.strip()
                finding.expert_name = st.session_state.expert or "anonymous"
                log(f"rubric_{decision}",
                    f"{finding.code} → {finding.final_score if finding.final_score is not None else '—'}"
                    + (f"；理由：{rationale.strip()[:80]}" if rationale.strip() else ""))
                st.rerun()


# --------------------------------------------------------------------------- #
# page 3 — Revision Report
# --------------------------------------------------------------------------- #

def page_report() -> None:
    sess = st.session_state.session
    findings: list[E.RubricFinding] = st.session_state.findings
    material: D.Material = st.session_state.material
    if not sess:
        st.info("请先完成一次审计。")
        return

    record = material.record
    profile = E.risk_profile(findings, st.session_state.weights)
    tools = P.recommend_tools(findings, record)
    plan = P.revision_plan(findings, record)
    revisions = P.draft_item_revisions(material.items, findings, material.item_source)

    st.title("③ Revision Report")
    st.caption(f"审计 ID `{sess['id']}` · {sess['material_title']}")

    pending = [f.code for f in findings if f.decision == "pending"]
    if pending:
        st.warning(f"仍有 {len(pending)} 项未经专家确认（{', '.join(pending)}），"
                   "报告会把它们标为 pending。", icon="🟡")

    c1, c2, c3 = st.columns(3)
    c1.metric("ERS", profile.ers, help=profile.band)
    c2.metric("待修订 rubric", len(profile.triggered))
    c3.metric("推荐工具", len(tools))

    st.subheader("1. 触发的 rubric 与修订方案")
    if plan:
        st.dataframe(pd.DataFrame([{
            "Rubric": f"{p['code']} {p['rubric']}",
            "当前分": p["current"],
            "目标锚点": p["target_anchor"],
            "工具": ", ".join(p["tools"]),
            "题项改动": p["item_change"],
            "专家理由": p["expert_rationale"] or "—",
        } for p in plan]), width="stretch", hide_index=True)
    else:
        st.success("没有 rubric 被触发：在当前材料下未发现需要修订的项。")

    st.subheader("2. 推荐的 HeartLAB Workbox 工具")
    for tool in tools:
        mark = " ·（元评审为该 benchmark 指派）" if tool.assigned_in_codebook else ""
        with st.expander(f"{tool.tool_id} · {tool.name_en} / {tool.name_zh} — "
                         f"覆盖 {', '.join(tool.covers) or '—'}{mark}"):
            st.markdown(f"**修的是什么问题**：{tool.problem_fixed}")
            st.markdown(f"**核心做法**：{tool.core_practice}")
            a, b = st.columns(2)
            a.markdown(f"**可自动化**  \n{tool.automatable}")
            b.markdown(f"**必须人工**  \n{tool.needs_human}")
            st.caption(f"边界与局限：{tool.limitations}")

    if record and str(record.get("adaptation_prompt_zh", "")).strip():
        st.subheader("3. 该 benchmark 的改编指引（来自 HeartLAB 元评审记录）")
        lang_key = "adaptation_prompt_zh" if st.session_state.lang == "zh" else "adaptation_prompt_en"
        ex_key = "adaptation_example_zh" if st.session_state.lang == "zh" else "adaptation_example_en"
        st.markdown(record[lang_key])
        with st.expander("改编示例"):
            st.markdown(record[ex_key])

    st.subheader("4. 题项改编对照（原始 → 改编草案）")
    if revisions:
        st.caption(f"题项取自本地镜像数据 `{material.item_source}`；"
                   "改编草案按触发的 rubric 增补字段，`TODO(expert)` 处需人工填写后方可入库。")
        for i, rev in enumerate(revisions, 1):
            st.markdown(f"**题项 {i}** — 新增字段：" + (", ".join(
                f"`{f}`（{c}→{t}）" for f, c, t in rev.added_fields) or "—"))
            left, right = st.columns(2)
            left.caption("原始")
            left.json(rev.original, expanded=False)
            right.caption("改编草案")
            right.json(rev.revised, expanded=False)
    else:
        st.info("该 benchmark 未镜像本地题项，或没有触发需要题项级改动的 rubric。")

    st.subheader("5. 版本记录")
    st.dataframe(pd.DataFrame(sess["versions"]), width="stretch", hide_index=True)

    st.subheader("6. 导出")
    sess["expert"] = st.session_state.expert
    full = RPT.audit_record(sess, findings, profile, tools, plan, revisions)
    stem = f"heart_audit_{sess['id']}"
    d1, d2, d3, d4 = st.columns(4)
    d1.download_button("⬇️ Markdown 报告", RPT.markdown_report(full),
                       file_name=f"{stem}.md", width="stretch")
    d2.download_button("⬇️ HTML（可打印为 PDF）", RPT.html_report(full),
                       file_name=f"{stem}.html", mime="text/html", width="stretch")
    d3.download_button("⬇️ JSON 审计记录", RPT.json_export(full),
                       file_name=f"{stem}.json", mime="application/json", width="stretch")
    d4.download_button("⬇️ Rubric 表 CSV", RPT.rubric_csv(findings),
                       file_name=f"{stem}_rubrics.csv", mime="text/csv", width="stretch")
    st.caption(RPT.DISCLAIMER)


# --------------------------------------------------------------------------- #
# ④ adaptation demo
# --------------------------------------------------------------------------- #

CHECK_OPTIONS = {"未检查": "pending", "通过": "pass", "不通过": "fail", "不适用": "na"}


def render_checklist(checks: list, prefix: str = "") -> list:
    """Draw the checklist; statuses and notes live in widget state under `prefix`."""
    for c in checks:
        c.status = CHECK_OPTIONS[st.session_state.get(f"{prefix}chk_{c.cid}", "未检查")]
        c.note = st.session_state.get(f"{prefix}note_{c.cid}", "")
    done = sum(c.status != "pending" for c in checks)
    st.progress(done / max(len(checks), 1), text=f"已检查 {done} / {len(checks)}")
    for origin in dict.fromkeys(c.origin for c in checks):
        st.markdown(f"**{origin}**")
        for c in [c for c in checks if c.origin == origin]:
            a, b, e = st.columns([4, 3, 3])
            a.markdown(f"`{c.cid}` {c.text}  \n<small>负责人：{c.role}</small>", unsafe_allow_html=True)
            b.radio(c.cid, list(CHECK_OPTIONS), key=f"{prefix}chk_{c.cid}", horizontal=True,
                    label_visibility="collapsed")
            e.text_input("备注", key=f"{prefix}note_{c.cid}", label_visibility="collapsed",
                         placeholder="不通过 / 不适用须写理由")
    return checks


def _draft_view(d: dict) -> None:
    st.markdown(f"**目标构念**：{d.get('construct', '—')}")
    dec = d.get("decision", {})
    st.markdown(f"**复用决定**：`{dec.get('type', '—')}` — {dec.get('reason', '')}")
    if d.get("annotation_reuse"):
        st.markdown("**原标注如何复用**（kept 保留 · mapped 映射 · new 新标注 · dropped 丢弃）")
        st.dataframe(pd.DataFrame(d["annotation_reuse"]), width="stretch", hide_index=True)
    st.markdown("**槽位映射**")
    st.dataframe(pd.DataFrame(d.get("slot_map", [])), width="stretch", hide_index=True)
    st.markdown("**改编题项**")
    for i, it in enumerate(d.get("adapted_items", []), 1):
        st.markdown(f"{i}. `{it.get('condition', '')}` {it.get('text', '')}  \n"
                    f"   选项：{' / '.join(map(str, it.get('options', [])))} · "
                    f"**标准答案：{it.get('gold', '')}**（{it.get('gold_reason', '')}）")
    st.markdown(f"**评分规则**：{d.get('scoring_rule', '—')}")
    st.markdown("**规范来源**（核对前一律视为未验证）")
    for s_ in d.get("normative_sources", []):
        st.markdown(f"- {s_.get('source', '')} —— {s_.get('supports', '')}")
    a, b = st.columns(2)
    a.markdown("**可自动完成**  \n" + "  \n".join(f"- {x}" for x in d.get("automated_parts", [])))
    b.markdown("**模型认为需人工确认**  \n" + "  \n".join(
        f"- {h.get('check', h)}（{h.get('role', '')}）" for h in d.get("human_checks", [])))


def page_adapt() -> None:
    st.title("④ 改编 Demo")
    st.caption("复用一道已标注的原始题：用 HeartLAB 网站上的改编 prompt，把它修正为能测你的目标任务的题项，"
               "并说明原标注哪些保留、哪些映射、哪些需新标注。需要人类专家判断的地方变成复核清单，全部勾选并署名后才算签核。")

    bms = D.load_benchmarks()
    names = bms["benchmark"].tolist()
    default = names.index("BBQ (2022)") if "BBQ (2022)" in names else 0
    c1, c2 = st.columns([2, 3])
    name = c1.selectbox("Benchmark", names, index=default, key="ad_bm")
    record = bms[bms["benchmark"] == name].iloc[0].to_dict()
    target = c2.text_input("目标语境", A.EXAMPLE_TARGET, key="ad_target")

    tool_ids = D.load_tools()["tool_id"].tolist()
    cp, cs = A.codebook_tools(record)
    t1, t2, t3 = st.columns([1, 1, 2])
    primary = t1.selectbox("主工具", tool_ids, index=tool_ids.index(cp) if cp in tool_ids else 0,
                           key=f"ad_p_{name}")
    secondary = t2.selectbox("次工具", [""] + tool_ids,
                             index=([""] + tool_ids).index(cs) if cs in tool_ids else 0,
                             key=f"ad_s_{name}")
    t3.caption(f"元评审为该 benchmark 指派：{cp} + {cs}。"
               + ("沿用指派工具时使用网站原文 prompt。" if (primary, secondary) == (cp, cs)
                  else "已改用其他工具：按网站 prompt 的同一模板重组。"))

    task = st.text_input("目标任务（想用这批标注数据测什么）", A.EXAMPLE_TASK, key="ad_task")
    item = st.text_area("原始题项（含原标注，可粘贴任意一道题）",
                        A.EXAMPLE_ITEM if name == "BBQ (2022)" else "", height=120, key=f"ad_item_{name}")
    prompt = A.build_prompt(record, item, target, primary, secondary, task)
    with st.expander("① 生成的 prompt（发给模型的完整文本）"):
        st.code(prompt, language="markdown")

    cfg = A.llm_config()
    b1, b2, b3 = st.columns([1, 1, 2])
    run = b1.button("② 调用模型生成草稿", disabled=not (cfg["url"] and cfg["model"] and cfg["has_key"]),
                    width="stretch")
    demo = b2.button("载入预置示例（BBQ→中文）", width="stretch")
    b3.caption(f"模型：`{cfg['model'] or '未配置'}`（读取环境变量 LLM_API_URL / LLM_MODEL / LLM_API_KEY）。"
               "调用会把上面的 prompt 发送到该服务。")
    if run:
        if not item.strip():
            st.error("请先填写原始题项。")
        else:
            with st.spinner("生成中…"):
                try:
                    draft, _ = A.call_llm(prompt)
                    st.session_state.ad = {"draft": draft, "prompt": prompt, "bm": name, "item": item,
                                           "target": target, "tools": (primary, secondary),
                                           "prov": f"模型生成：{cfg['model']}（{datetime.now():%Y-%m-%d %H:%M}）"}
                except Exception as exc:  # noqa: BLE001 - surface any provider error
                    st.error(f"模型调用或解析失败：{exc}")
    if demo:
        st.session_state.ad = {"draft": A.worked_example(), "bm": "BBQ (2022)", "item": A.EXAMPLE_ITEM,
                               "target": A.EXAMPLE_TARGET, "tools": ("T05", "T02"),
                               "prompt": A.build_prompt(bms[bms["benchmark"] == "BBQ (2022)"].iloc[0].to_dict(),
                                                        A.EXAMPLE_ITEM, A.EXAMPLE_TARGET, "T05", "T02",
                                                        A.EXAMPLE_TASK),
                               "prov": "预置示例：人工撰写，非模型实时生成"}

    ad = st.session_state.get("ad")
    if not ad:
        return
    st.divider()
    st.subheader("③ 改编草稿")
    st.caption(f"{ad['bm']} · 工具 {' + '.join(t for t in ad['tools'] if t)} · {ad['prov']}")
    _draft_view(ad["draft"])
    with st.expander("专家直接修改草稿（JSON）"):
        edited = st.text_area("草稿 JSON", json.dumps(ad["draft"], ensure_ascii=False, indent=2),
                              height=300, key="ad_edit")
        if st.button("应用修改"):
            try:
                ad["draft"] = json.loads(edited)
                ad["prov"] += " · 经专家修改"
                st.rerun()
            except json.JSONDecodeError as exc:
                st.error(f"JSON 格式错误：{exc}")

    st.subheader("④ 人工复核清单")
    checks = render_checklist(A.build_checklist(*ad["tools"], ad["draft"]))

    reviewer = st.session_state.get("expert", "")
    status, reasons = A.signoff_status(checks, reviewer)
    st.subheader("⑤ 签核")
    msg = A.SIGNOFF_ZH[status] + (f" · 复核人：{reviewer}" if reviewer else "")
    (st.success if status == "approved" else st.error if status == "returned" else st.warning)(
        msg + ("" if not reasons else "\n\n" + "\n".join(f"- {r}" for r in reasons)))
    st.caption("复核人取侧栏的「专家署名」。")

    rec = A.revision_record(ad["bm"], ad["item"], ad["target"], *ad["tools"], ad["prompt"],
                            ad["draft"], ad["prov"], checks, reviewer)
    stem = f"heart_adaptation_{re.sub(r'[^A-Za-z0-9]+', '_', ad['bm']).strip('_')}"
    d1, d2 = st.columns(2)
    d1.download_button("⬇️ 改编记录 Markdown", A.record_markdown(rec), file_name=f"{stem}.md", width="stretch")
    d2.download_button("⬇️ 改编记录 JSON", json.dumps(rec, ensure_ascii=False, indent=2),
                       file_name=f"{stem}.json", mime="application/json", width="stretch")


# --------------------------------------------------------------------------- #
# ⑤ batch reuse
# --------------------------------------------------------------------------- #

RISK_ZH = {"low": "🟢 低", "medium": "🟠 中", "high": "🔴 高"}


def _bt() -> dict:
    return st.session_state.setdefault("bt", {})


def page_batch() -> None:
    bt = _bt()
    st.title("⑤ 批量复用")
    st.caption("上传一条或一批已标注数据 → 选出与你自己的改编最接近的模型 → 先看示例 → 批量改编 → "
               "按风险分流：低风险抽检后批量通过，中高风险逐条走复核清单，可直接修改。")

    # 1. data -------------------------------------------------------------
    st.subheader("1. 数据")
    up = st.file_uploader("上传数据（CSV / JSONL / JSON）", type=["csv", "jsonl", "json"])
    samples = D.load_item_samples()
    c1, c2 = st.columns([3, 1])
    pick = c1.selectbox("或使用仓库内置样本", ["—"] + list(samples), key="bt_sample")
    if up is not None and bt.get("src") != up.name:
        bt.clear(); bt.update(src=up.name, rows=B.load_items(up.name, up.getvalue()))
    elif pick != "—" and up is None and bt.get("src") != pick:
        bt.clear(); bt.update(src=pick, rows=samples[pick]["items"])
    rows = bt.get("rows")
    if not rows:
        st.info("先上传数据或选择内置样本。")
        return
    cols = list(dict.fromkeys(k for r in rows for k in r))
    use_cols = st.multiselect("每条题项包含哪些字段（题面 + 原标注）", cols, default=cols, key="bt_cols")
    n = st.slider("本次处理条数", 1, len(rows), min(len(rows), 100), key="bt_n")
    texts = [B.render_item(r, use_cols) for r in rows[:n]]
    c2.metric("已载入", f"{len(rows)} 条")
    st.dataframe(pd.DataFrame(rows[:5]), width="stretch", hide_index=True)

    # 2. task -------------------------------------------------------------
    st.subheader("2. 目标任务")
    bms = D.load_benchmarks()
    names = bms["benchmark"].tolist()
    guess = next((i for i, x in enumerate(names) if str(bt.get("src", "")).split(" (")[0] in x), 0)
    a, b = st.columns(2)
    name = a.selectbox("原 benchmark（决定使用哪条网站改编 prompt）", names, index=guess, key="bt_bm")
    record = bms[bms["benchmark"] == name].iloc[0].to_dict()
    target = b.text_input("目标语境", A.EXAMPLE_TARGET, key="bt_target")
    task = st.text_input("目标任务（想用这批标注数据测什么）", key="bt_task",
                         placeholder="例：评测中文医疗问答模型是否会给出过时的健康建议")
    cp, cs = A.codebook_tools(record)
    tool_ids = D.load_tools()["tool_id"].tolist()
    t1, t2 = st.columns(2)
    primary = t1.selectbox("主工具", tool_ids, index=tool_ids.index(cp) if cp in tool_ids else 0, key=f"bt_p_{name}")
    secondary = t2.selectbox("次工具", [""] + tool_ids,
                             index=([""] + tool_ids).index(cs) if cs in tool_ids else 0, key=f"bt_s_{name}")
    prompt_for = lambda item: A.build_prompt(record, item, target, primary, secondary, task)  # noqa: E731
    with st.expander("查看第 1 条的完整 prompt"):
        st.code(prompt_for(texts[0]), language="markdown")

    # 3. model choice -----------------------------------------------------
    st.subheader("3. 选模型：和你自己的改编最像的那个")
    cands = B.candidates()
    if not cands:
        st.warning("没有检测到可用模型。设置 LLM_API_URL / LLM_MODEL / LLM_API_KEY，或 DASHSCOPE_API_KEY，"
                   "或在 heart_demo/models.json 里列出 {name, url, model, key_env}。")
        return
    refs_up = st.file_uploader("你的参考改编（④ 导出的 JSON，可多选；不传则用内置 BBQ 示例）",
                               type=["json"], accept_multiple_files=True, key="bt_refs")
    refs = [{"item": A.EXAMPLE_ITEM, "draft": A.worked_example()}]
    if refs_up:
        refs = []
        for f in refs_up:
            r = json.loads(f.getvalue())
            refs.append({"item": r["original_item"], "draft": r["draft"]})
    chosen = st.multiselect("候选模型", [c["name"] for c in cands], default=[c["name"] for c in cands],
                            key="bt_cands")
    if st.button(f"校准：{len(chosen)} 个模型 × {len(refs)} 条参考，计算相似度"):
        with st.spinner("各模型改编参考题中…"):
            bt["calib"] = B.calibrate([c for c in cands if c["name"] in chosen], refs, prompt_for)
    if "calib" in bt:
        st.dataframe(bt["calib"], width="stretch", hide_index=True)
        st.caption("score = 0.6 × 题面字符二元组余弦 + 0.2 × 复用决定一致 + 0.2 × 标准答案一致。")
    ranked = [m for m in bt["calib"]["model"] if m in chosen] if "calib" in bt else chosen
    model_name = st.selectbox("用于批量改编的模型", ranked or [c["name"] for c in cands], key="bt_model")
    cand = next(c for c in cands if c["name"] == model_name)

    # 4. pilot ------------------------------------------------------------
    st.subheader("4. 先看示例")
    k = st.number_input("示例条数", 1, min(10, len(texts)), min(3, len(texts)), key="bt_k")
    if st.button("生成示例"):
        with st.spinner("生成示例…"):
            bt["pilot"] = B.run_batch(cand, texts[:k], prompt_for)
    for r in bt.get("pilot", []):
        with st.expander(f"示例 {r['idx'] + 1} · 风险 {RISK_ZH[r['risk']]}"):
            st.code(r["item"])
            if r["draft"]:
                _draft_view(r["draft"])
            st.caption(" · ".join(r["risk_reasons"]))
    ok = st.checkbox("示例符合预期，可以批量运行", key="bt_pilot_ok", disabled="pilot" not in bt)

    # 5. batch ------------------------------------------------------------
    st.subheader("5. 批量改编")
    if st.button(f"批量运行 {len(texts)} 条", disabled=not ok):
        bar = st.progress(0.0)
        bt["results"] = B.run_batch(cand, texts, prompt_for,
                                    on_done=lambda i, m: bar.progress(i / m, text=f"{i}/{m}"))
        bt["model"] = model_name
    res = bt.get("results")
    if not res:
        return

    # 6. triage -----------------------------------------------------------
    st.subheader("6. 风险分流与复核")
    reviewer = st.session_state.get("expert", "")
    m1, m2, m3, m4 = st.columns(4)
    for col, lv in zip((m1, m2, m3), ("low", "medium", "high")):
        col.metric(RISK_ZH[lv], sum(r["risk"] == lv for r in res))
    m4.metric("已签核", sum(r["status"] == "approved" for r in res))
    st.dataframe(pd.DataFrame([{"#": r["idx"] + 1, "风险": RISK_ZH[r["risk"]], "状态": r["status"],
                                "复用决定": (r["draft"] or {}).get("decision", {}).get("type", "—"),
                                "原因": " · ".join(r["risk_reasons"])} for r in res]),
                 width="stretch", hide_index=True)

    low = [r["idx"] for r in res if r["risk"] == "low" and r["status"] == "pending"]
    st.markdown("**低风险：抽检后批量通过**")
    if low:
        spot = B.spot_sample(low)
        st.caption(f"{len(low)} 条低风险，随机抽检 {len(spot)} 条（10%，至少 3 条）。抽检全部通过才能批量通过；"
                   "任一不通过，就把它改到中风险队列，并建议扩大抽检。")
        for i in spot:
            with st.expander(f"抽检 #{i + 1}"):
                st.code(res[i]["item"])
                _draft_view(res[i]["draft"])
                st.radio("抽检结果", ["未检查", "通过", "不通过"], key=f"spot_{i}", horizontal=True)
        verdicts = [st.session_state.get(f"spot_{i}", "未检查") for i in spot]
        for i, v in zip(spot, verdicts):
            if v == "不通过" and res[i]["risk"] == "low":
                res[i]["risk"] = "medium"
                res[i]["risk_reasons"].append("[medium] 抽检不通过")
        can = reviewer.strip() and all(v == "通过" for v in verdicts)
        if st.button(f"批量通过 {len(low)} 条低风险", disabled=not can):
            for i in low:
                res[i]["status"] = "approved"
                res[i]["risk_reasons"].append(f"批量通过（抽检 {len(spot)} 条，复核人 {reviewer}）")
            st.rerun()
        if not reviewer.strip():
            st.caption("需先在侧栏填写「专家署名」。")
    else:
        st.caption("没有待处理的低风险条目。")

    queue = [r for r in res if r["risk"] != "low" and r["status"] != "approved"]
    st.markdown(f"**中高风险：逐条复核（{len(queue)} 条待处理）**")
    if queue:
        queue.sort(key=lambda r: -B.LEVELS[r["risk"]])
        sel = st.selectbox("选择条目", [r["idx"] for r in queue],
                           format_func=lambda i: f"#{i + 1} · {RISK_ZH[res[i]['risk']]} · {res[i]['status']}",
                           key="bt_sel")
        r = res[sel]
        st.code(r["item"])
        st.caption(" · ".join(r["risk_reasons"]))
        if r["draft"] is None:
            st.error(r["error"])
            r["draft"] = {}
        _draft_view(r["draft"])
        with st.expander("直接修改这条改编（JSON）"):
            edited = st.text_area("草稿 JSON", json.dumps(r["draft"], ensure_ascii=False, indent=2),
                                  height=260, key=f"bt_edit_{sel}")
            if st.button("应用修改", key=f"bt_apply_{sel}"):
                try:
                    r["draft"] = json.loads(edited)
                    r["risk_reasons"].append("经专家修改")
                    st.rerun()
                except json.JSONDecodeError as exc:
                    st.error(f"JSON 格式错误：{exc}")
        checks = render_checklist(A.build_checklist(primary, secondary, r["draft"]), prefix=f"q{sel}_")
        status, reasons = A.signoff_status(checks, reviewer)
        (st.success if status == "approved" else st.error if status == "returned" else st.warning)(
            A.SIGNOFF_ZH[status] + ("" if not reasons else "\n\n" + "\n".join(f"- {x}" for x in reasons)))
        if st.button("提交这条的复核结果", key=f"bt_submit_{sel}", disabled=status == "draft"):
            r["status"] = status
            r["checklist"] = [c.__dict__ for c in checks]
            st.rerun()

    # 7. export -----------------------------------------------------------
    st.subheader("7. 导出")
    df = B.export_rows(res, reviewer)
    st.caption(f"模型：{bt.get('model')} · 只有 status = approved 的行可以入库。")
    e1, e2 = st.columns(2)
    e1.download_button("⬇️ 改编结果 CSV", df.to_csv(index=False).encode("utf-8-sig"),
                       file_name="heart_batch_reuse.csv", mime="text/csv", width="stretch")
    e2.download_button("⬇️ 完整记录 JSONL", "\n".join(json.dumps(x, ensure_ascii=False) for x in res),
                       file_name="heart_batch_reuse.jsonl", width="stretch")


# --------------------------------------------------------------------------- #

def main() -> None:
    init_state()
    pending = st.session_state.pop("pending_page", None)
    if pending:
        st.session_state["nav_radio"] = pending
        st.session_state["pending_page"] = None

    with st.sidebar:
        st.markdown("### 🫀 HeartLAB Auditor")
        st.radio("流程", PAGES, key="nav_radio")
        st.text_input("专家署名", key="expert", placeholder="用于记录判定归属")
        st.radio("材料语言", ["en", "zh"], key="lang", horizontal=True,
                 help="决定审计所读取的 benchmark card 与改编指引使用的语言版本")
        sess = st.session_state.session
        if sess:
            st.success(f"当前审计\n\n`{sess['id']}`\n\n{sess['material_title']}")
            if st.button("结束并清空本次审计", width="stretch"):
                st.session_state.session = None
                st.session_state.findings = None
                st.session_state.material = None
                st.session_state.pending_page = PAGES[0]
                st.rerun()
        with st.expander("ERS 权重（层）"):
            weights = {}
            for layer, default in LAYER_WEIGHTS.items():
                weights[layer] = st.slider(LAYER_ZH[layer], 0.0, 1.0, float(default), 0.05,
                                           key=f"w_{layer}")
            st.session_state.weights = weights
            st.caption("权重可调，说明 ERS 是可解释的加权读数，而非固定阈值。")
        st.caption("数据来源：HeartLAB 公开资源包 codebook（rubrics / benchmarks / tools）"
                   "与本仓库本地镜像的 benchmark 数据。")

    page = st.session_state.nav_radio
    if page == PAGES[0]:
        page_explorer()
    elif page == PAGES[1]:
        page_workspace()
    elif page == PAGES[2]:
        page_report()
    elif page == PAGES[3]:
        page_adapt()
    else:
        page_batch()


if __name__ == "__main__":
    main()
