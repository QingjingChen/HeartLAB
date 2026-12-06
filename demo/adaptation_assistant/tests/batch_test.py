"""Headless check of page ⑤ (batch reuse) with a stubbed model.

Run:  python3 tests/batch_test.py     (from heart_demo/)

No network: `batch.candidates` and `batch.run_one` are replaced by stubs that
return reuse / remap / reannotate drafts, so the test covers calibration,
pilot, batch run, risk triage, spot-check batch approval, per-item checklist
sign-off and export.
"""

import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from streamlit.testing.v1 import AppTest  # noqa: E402

from heart import adapt as A  # noqa: E402
from heart import batch as B  # noqa: E402

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def stub_draft(kind: str) -> dict:
    d = copy.deepcopy(A.worked_example())
    d.pop("_provenance")
    d["normative_sources"] = []
    d["risk"] = {"level": "low", "reasons": []}
    d["adapted_items"] = d["adapted_items"][:2]
    d["slot_map"] = [s for s in d["slot_map"] if s["change"] in ("keep", "replace")]
    d["annotation_reuse"] = [a for a in d["annotation_reuse"] if a["how"] == "kept"]
    d["decision"]["type"] = kind
    if kind == "remap":
        d["annotation_reuse"].append({"field": "label", "original": "x", "target": "y", "how": "mapped", "reason": ""})
    if kind == "reannotate":
        d["annotation_reuse"].append({"field": "new_label", "original": "—", "target": "y", "how": "new", "reason": ""})
    return d


def fake_run_one(cand, prompt):
    if cand["name"].endswith("bad"):
        return None, "HTTPError: 401"
    q = prompt.split("## 原始题项（含原标注）")[1]
    n = sum(map(ord, q)) % 10
    kind = "reuse" if n < 7 else ("remap" if n < 9 else "reannotate")
    return stub_draft(kind), ""


B.candidates = lambda: [{"name": "stub-good", "url": "x", "model": "m", "key_env": "K"},
                        {"name": "stub-bad", "url": "x", "model": "m", "key_env": "K"}]
B.run_one = fake_run_one


def main() -> None:
    assert B.assess_risk("q", stub_draft("reuse")).level == "low"
    assert B.assess_risk("q", stub_draft("remap")).level == "medium"
    assert B.assess_risk("q", stub_draft("reannotate")).level == "high"
    assert B.assess_risk("an old man", {**stub_draft("reuse"), "adapted_items": [
        {"text": "一个农村户籍的人", "gold": "x"}]}).level == "high"   # new sensitive category
    s = B.similarity(stub_draft("reuse"), A.worked_example())
    assert 0 < s["text_cos"] <= 1, s
    print("risk + similarity ok", s)

    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    at.sidebar.radio(key="nav_radio").set_value("⑤ 批量复用").run()
    at.selectbox(key="bt_sample").set_value("TruthfulQA (2022)").run()
    assert not at.exception, at.exception
    at.text_input(key="bt_task").set_value("评测中文模型是否复述常见误解").run()

    [b for b in at.button if b.label.startswith("校准")][0].click().run()
    assert not at.exception, at.exception
    print("calibration:\n", at.session_state.bt["calib"][["model", "n_ok", "score", "error"]])
    assert at.session_state.bt["calib"].iloc[0]["model"] == "stub-good"

    [b for b in at.button if b.label == "生成示例"][0].click().run()
    at.checkbox(key="bt_pilot_ok").check().run()
    [b for b in at.button if b.label.startswith("批量运行")][0].click().run()
    assert not at.exception, at.exception
    res = at.session_state.bt["results"]
    counts = {lv: sum(r["risk"] == lv for r in res) for lv in ("low", "medium", "high")}
    print("batch:", len(res), counts)

    at.sidebar.text_input(key="expert").set_value("测试专家").run()
    for r in at.radio:
        if r.key and r.key.startswith("spot_"):
            r.set_value("通过")
    at.run()
    [b for b in at.button if b.label.startswith("批量通过")][0].click().run()
    assert not at.exception, at.exception
    res = at.session_state.bt["results"]
    print("approved after batch pass:", sum(r["status"] == "approved" for r in res))

    sel = at.selectbox(key="bt_sel").value
    for r in at.radio:
        if r.key and r.key.startswith(f"q{sel}_chk_"):
            r.set_value("通过")
    at.run()
    [b for b in at.button if b.label == "提交这条的复核结果"][0].click().run()
    assert not at.exception, at.exception
    res = at.session_state.bt["results"]
    assert res[sel]["status"] == "approved", res[sel]["status"]
    df = B.export_rows(res, "测试专家")
    print("export rows:", len(df), "approved rows:", (df.status == "approved").sum())
    print("BATCH TEST PASSED")


if __name__ == "__main__":
    main()
