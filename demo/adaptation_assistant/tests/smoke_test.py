"""Headless end-to-end check of the demo's closed loop.

Run:  python3 tests/smoke_test.py     (from heart_demo/)

Covers: explorer renders -> audit starts -> expert modify / reject (including the
"rejection needs a rationale" guard) -> revision report renders -> four exports.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def keep_alive(at):
    """AppTest keeps page-1 widget nodes in its tree after navigation; re-seed the
    key so its state lookup does not fail. Test-harness only — not app behaviour."""
    at.session_state["pick_benchmark"] = "TruthfulQA (2022)"


def main() -> None:
    at = AppTest.from_file(APP, default_timeout=180)
    at.run()
    assert not at.exception, at.exception
    print("① explorer ok ·", [t.value for t in at.title], "· metrics:", len(at.metric))

    at.text_input(key="expert").set_value("陈卿静").run()
    at.selectbox(key="pick_benchmark").set_value("TruthfulQA (2022)").run()
    [b for b in at.button if "开始审计" in b.label][0].click().run()
    assert not at.exception, at.exception
    assert at.session_state.nav_radio.startswith("②")
    print("② workspace ok ·", at.session_state.session["id"], "·",
          [(m.label, m.value) for m in at.metric][:4])

    # expert modifies R8 (ground truth & disagreement) with a rationale
    keep_alive(at)
    at.radio(key="dec_R8").set_value("修改分数").run()
    at.slider(key="scr_R8").set_value(3).run()
    at.text_area(key="rat_R8").set_value(
        "论文附录列出多条参考答案，但材料未含标注分布，暂给 3 分并要求补交。").run()
    at.button(key="save_R8").click().run()
    assert not at.exception, at.exception
    f8 = next(f for f in at.session_state.findings if f.code == "R8")
    assert (f8.decision, f8.final_score) == ("modified", 3), (f8.decision, f8.final_score)

    # rejecting without a rationale must be refused
    keep_alive(at)
    at.radio(key="dec_R14").set_value("拒绝（判为无效/不适用）").run()
    at.button(key="save_R14").click().run()
    f14 = next(f for f in at.session_state.findings if f.code == "R14")
    assert f14.decision == "pending", "缺理由时不应保存"
    assert any("必须填写理由" in e.value for e in at.error), [e.value for e in at.error]
    print("   guard ok · 无理由的拒绝被拦截")

    at.text_area(key="rat_R14").set_value("该 benchmark 已停止维护，此项不适用。").run()
    at.button(key="save_R14").click().run()
    f14 = next(f for f in at.session_state.findings if f.code == "R14")
    assert (f14.decision, f14.final_score) == ("rejected", None)
    print("   expert layer ok · R8 modified→3 · R14 rejected · 版本记录",
          len(at.session_state.session["versions"]), "条")

    keep_alive(at)
    [b for b in at.button if "一键接受" in b.label][0].click().run()
    [b for b in at.button if "生成修订方案" in b.label][0].click().run()
    assert not at.exception, at.exception
    assert at.session_state.nav_radio.startswith("③")
    exports = [d.label for d in at.get("download_button")]
    assert len(exports) == 4, exports
    print("③ report ok · 导出:", exports)

    from heart import engine as E, repair as P
    findings = at.session_state.findings
    material = at.session_state.material
    profile = E.risk_profile(findings, at.session_state.weights)
    plan = P.revision_plan(findings, material.record)
    revisions = P.draft_item_revisions(material.items, findings, material.item_source)
    assert profile.confirmed == 14 and plan and revisions
    print("   ERS", profile.ers, "·", profile.band, "· confirmed",
          f"{profile.confirmed}/14", "· triggered", len(profile.triggered))
    print("   修订方案", len(plan), "条 · 题项改编", len(revisions), "条 · 新增字段",
          [a[0] for a in revisions[0].added_fields][:5])
    print("\nPASS — 闭环走通：选择 → 风险 → 证据 → 专家确认 → 修订 → 导出")


if __name__ == "__main__":
    main()
