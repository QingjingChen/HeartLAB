"""Headless check of page ④ (adaptation demo).

Run:  python3 tests/adapt_test.py     (from heart_demo/)

Loads the worked example (no model call), then checks the sign-off rules:
untouched -> draft; all pass + reviewer -> approved; a failed check without a
note -> draft; with a note -> returned.  Also exercises the prompt builder and
the JSON parser on a fenced model reply.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from streamlit.testing.v1 import AppTest  # noqa: E402

from heart import adapt as A  # noqa: E402
from heart.data import load_benchmarks  # noqa: E402

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def signoff_text(at) -> str:
    boxes = [*at.success, *at.error, *at.warning]
    return " | ".join(b.value for b in boxes)


def main() -> None:
    # unit: prompt keeps the website prompt verbatim with codebook tools
    rec = load_benchmarks().query("benchmark == 'BBQ (2022)'").iloc[0].to_dict()
    p = A.build_prompt(rec, A.EXAMPLE_ITEM, A.EXAMPLE_TARGET, *A.codebook_tools(rec))
    assert rec["adaptation_prompt_zh"] in p and "verified" in p
    p2 = A.build_prompt(rec, A.EXAMPLE_ITEM, A.EXAMPLE_TARGET, "T05", "T02")
    assert "T05 文化与跨语言适配流程" in p2 and "T02 规范来源与决策边界台账" in p2
    assert A.parse_json('好的：\n```json\n{"a": "}", "b": [1]}\n```')["b"] == [1]
    print("prompt + parser ok")

    at = AppTest.from_file(APP, default_timeout=180)
    at.run()
    at.sidebar.radio(key="nav_radio").set_value("④ 改编 Demo").run()
    assert not at.exception, at.exception
    [b for b in at.button if "预置示例" in b.label][0].click().run()
    assert not at.exception, at.exception
    cids = [r.key[4:] for r in at.radio if r.key and r.key.startswith("chk_")]
    print("checklist items:", len(cids), cids)
    assert "草稿" in signoff_text(at), signoff_text(at)

    at.sidebar.text_input(key="expert").set_value("测试专家").run()
    for cid in cids:
        at.radio(key=f"chk_{cid}").set_value("通过")
    at.run()
    assert "已签核" in signoff_text(at), signoff_text(at)
    print("all pass ->", signoff_text(at))

    at.radio(key=f"chk_{cids[0]}").set_value("不通过").run()
    assert "必须写理由" in signoff_text(at), signoff_text(at)
    at.text_input(key=f"note_{cids[0]}").set_value("缺本地来源").run()
    assert "退回修改" in signoff_text(at), signoff_text(at)
    print("one fail ->", signoff_text(at))

    labels = [d.label for d in at.get("download_button")]
    print("downloads:", labels)
    print("ADAPT TEST PASSED")


if __name__ == "__main__":
    main()
