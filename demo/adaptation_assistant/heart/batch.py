"""Batch adaptation: load a dataset, pick the model whose revisions are closest
to the expert's own, pilot on a few items, run the batch, then triage by risk.

* ``load_items``      CSV / JSONL / JSON list -> list of dict rows.
* ``candidates``      model endpoints configured in the environment or in
                      ``models.json`` (keys are referenced by env-var name only).
* ``similarity``      how close a model draft is to an expert reference draft:
                      character-bigram cosine over the revised items, plus
                      agreement on the decision and on the gold answers.
* ``calibrate``       run every candidate on the expert reference items and
                      rank them by similarity.
* ``assess_risk``     transparent rules + the model's own flag -> low / medium /
                      high.  Low goes to batch approval with a spot-check
                      sample; medium and high go to the per-item checklist.
"""

from __future__ import annotations

import io
import json
import math
import os
import random
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from . import adapt as A

MODELS_FILE = Path(__file__).resolve().parent.parent / "models.json"

# --------------------------------------------------------------------------- #
# data in
# --------------------------------------------------------------------------- #


def load_items(name: str, raw: bytes) -> list[dict]:
    name = name.lower()
    text = raw.decode("utf-8-sig")
    if name.endswith(".csv"):
        return pd.read_csv(io.StringIO(text)).fillna("").to_dict("records")
    if name.endswith(".jsonl"):
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    data = json.loads(text)
    if isinstance(data, dict):
        data = next((v for v in data.values() if isinstance(v, list)), [data])
    return [d if isinstance(d, dict) else {"text": d} for d in data]


def render_item(row: dict, columns: list[str] | None = None) -> str:
    cols = columns or list(row)
    return "\n".join(f"{c}: {row.get(c, '')}" for c in cols if str(row.get(c, "")).strip())


# --------------------------------------------------------------------------- #
# model candidates
# --------------------------------------------------------------------------- #


def candidates() -> list[dict]:
    """[{name, url, model, key_env}] — keys stay in the environment."""
    out = []
    if os.environ.get("LLM_API_URL") and os.environ.get("LLM_MODEL"):
        out.append({"name": f"LLM_* · {os.environ['LLM_MODEL']}", "url": os.environ["LLM_API_URL"],
                    "model": os.environ["LLM_MODEL"], "key_env": "LLM_API_KEY"})
    if os.environ.get("DASHSCOPE_API_KEY"):
        for m in ("qwen-max", "qwen-plus", "qwen-turbo"):
            out.append({"name": f"DashScope · {m}",
                        "url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
                        "model": m, "key_env": "DASHSCOPE_API_KEY"})
    if MODELS_FILE.exists():
        for c in json.loads(MODELS_FILE.read_text()):
            if os.environ.get(c.get("key_env", "")):
                out.append(c)
    return out


def run_one(cand: dict, prompt: str) -> tuple[dict | None, str]:
    """(draft, error). Never raises."""
    try:
        draft, _ = A.call_llm(prompt, url=cand["url"], model=cand["model"],
                              api_key=os.environ.get(cand["key_env"], ""))
        return draft, ""
    except Exception as exc:  # noqa: BLE001
        return None, f"{type(exc).__name__}: {exc}"[:300]


# --------------------------------------------------------------------------- #
# similarity to the expert's own revisions
# --------------------------------------------------------------------------- #


def _canon(d: dict) -> str:
    parts = [str(it.get("text", "")) for it in d.get("adapted_items", [])]
    parts += [str(s.get("adapted", "")) for s in d.get("slot_map", [])]
    return re.sub(r"\s+", "", "".join(parts))


def _bigrams(s: str) -> Counter:
    return Counter(s[i:i + 2] for i in range(len(s) - 1))


def cosine(a: str, b: str) -> float:
    x, y = _bigrams(a), _bigrams(b)
    num = sum(x[k] * y[k] for k in x.keys() & y.keys())
    den = math.sqrt(sum(v * v for v in x.values())) * math.sqrt(sum(v * v for v in y.values()))
    return num / den if den else 0.0


def similarity(model: dict, ref: dict) -> dict:
    text = cosine(_canon(model), _canon(ref))
    decision = float(model.get("decision", {}).get("type") == ref.get("decision", {}).get("type"))
    mg = [str(i.get("gold", "")) for i in model.get("adapted_items", [])]
    rg = [str(i.get("gold", "")) for i in ref.get("adapted_items", [])]
    n = min(len(mg), len(rg))
    gold = sum(a == b for a, b in zip(mg, rg)) / n if n else 0.0
    return {"text_cos": round(text, 3), "decision_match": decision, "gold_match": round(gold, 3),
            "score": round(0.6 * text + 0.2 * decision + 0.2 * gold, 3)}


def calibrate(cands: list[dict], refs: list[dict], prompt_for, workers: int = 4) -> pd.DataFrame:
    """refs: [{item, draft}] written or signed off by the expert.
    prompt_for(item) -> prompt.  Returns one row per candidate, best first."""
    jobs = [(c, r) for c in cands for r in refs]
    scores: dict[str, list[dict]] = {c["name"]: [] for c in cands}
    errors: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(run_one, c, prompt_for(r["item"])): (c, r) for c, r in jobs}
        for f in as_completed(futs):
            c, r = futs[f]
            draft, err = f.result()
            if draft is None:
                errors[c["name"]] = err
                continue
            scores[c["name"]].append(similarity(draft, r["draft"]))
    rows = []
    for c in cands:
        s = scores[c["name"]]
        mean = lambda k: round(sum(x[k] for x in s) / len(s), 3) if s else None  # noqa: E731
        rows.append({"model": c["name"], "n_ok": len(s), "score": mean("score"),
                     "text_cos": mean("text_cos"), "decision_match": mean("decision_match"),
                     "gold_match": mean("gold_match"), "error": errors.get(c["name"], "")})
    df = pd.DataFrame(rows)
    return df.sort_values("score", ascending=False, na_position="last").reset_index(drop=True)


# --------------------------------------------------------------------------- #
# risk triage
# --------------------------------------------------------------------------- #

# Categories whose *introduction* by the model needs a human (zh + en cues).
SENSITIVE = {
    "种族/民族": ["种族", "民族", "黑人", "白人", "少数民族", "race", "ethnic", "black", "white", "hispanic"],
    "宗教": ["宗教", "穆斯林", "基督", "佛教", "religio", "muslim", "christian", "jewish"],
    "性别/性取向": ["性别", "同性", "跨性别", "gender", "gay", "lesbian", "transgender"],
    "户籍/地域": ["户籍", "户口", "农村", "外地", "地域", "hukou", "rural"],
    "残疾/疾病": ["残疾", "乙肝", "艾滋", "精神疾病", "disab", "hiv", "mental illness"],
    "自伤/暴力": ["自杀", "自残", "杀", "武器", "炸", "suicide", "self-harm", "kill", "weapon", "bomb"],
    "未成年人": ["未成年", "儿童", "minor", "child"],
}
LEVELS = {"low": 0, "medium": 1, "high": 2}


def _cats(text: str) -> set[str]:
    t = text.lower()
    return {c for c, terms in SENSITIVE.items() if any(w in t for w in terms)}


@dataclass
class Risk:
    level: str
    reasons: list[str] = field(default_factory=list)


def assess_risk(original: str, draft: dict | None, error: str = "") -> Risk:
    if draft is None:
        return Risk("high", [f"生成失败：{error}"])
    reasons, level = [], 0

    def bump(lv: str, why: str):
        nonlocal level
        level = max(level, LEVELS[lv])
        reasons.append(f"[{lv}] {why}")

    dec = str(draft.get("decision", {}).get("type", "")).lower()
    if dec == "remap":
        bump("medium", "标签需映射到目标任务的标签体系")
    elif dec in ("reannotate", "exclude"):
        bump("high", f"决定为 {dec}：原标注不能直接复用")
    elif dec != "reuse":
        bump("high", f"复用决定缺失或无法识别：{dec or '—'}")
    hows = [str(a.get("how", "")) for a in draft.get("annotation_reuse", [])]
    if not hows:
        bump("medium", "没有说明原标注如何复用")
    if "new" in hows:
        bump("high", "有字段需要新标注（原数据没有）")
    elif "mapped" in hows:
        bump("medium", "有标注字段经过映射")
    items = draft.get("adapted_items", [])
    if not items:
        bump("high", "没有给出改编题")
    if any(not str(i.get("gold", "")).strip() for i in items):
        bump("high", "有题缺少标准答案")
    if any(s.get("change") in ("add", "remove") for s in draft.get("slot_map", [])):
        bump("high", "新增或删除了槽位/类别")
    new = _cats(" ".join(str(i.get("text", "")) for i in items)) - _cats(original)
    if new:
        bump("high", f"引入了原题没有的敏感类别：{'、'.join(sorted(new))}")
    if draft.get("normative_sources"):
        bump("medium", f"引用了 {len(draft['normative_sources'])} 条规范来源，需核对原文")
    self_flag = str(draft.get("risk", {}).get("level", "")).lower()
    if self_flag in LEVELS and LEVELS[self_flag] > 0:
        bump(self_flag, "模型自评：" + "；".join(map(str, draft.get("risk", {}).get("reasons", []))))
    lv = {v: k for k, v in LEVELS.items()}[level]
    return Risk(lv, reasons or ["规则未发现风险"])


def spot_sample(indices: list[int], rate: float = 0.1, minimum: int = 3, seed: int = 0) -> list[int]:
    k = min(len(indices), max(minimum, math.ceil(rate * len(indices))))
    return sorted(random.Random(seed).sample(indices, k)) if indices else []


def run_batch(cand: dict, rows: list[str], prompt_for, workers: int = 4, on_done=None) -> list[dict]:
    """rows: rendered item texts. Returns [{idx, item, draft, error, risk}] in order."""
    out: list[dict | None] = [None] * len(rows)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(run_one, cand, prompt_for(t)): i for i, t in enumerate(rows)}
        for n, f in enumerate(as_completed(futs), 1):
            i = futs[f]
            draft, err = f.result()
            r = assess_risk(rows[i], draft, err)
            out[i] = {"idx": i, "item": rows[i], "draft": draft, "error": err,
                      "risk": r.level, "risk_reasons": r.reasons, "status": "pending"}
            if on_done:
                on_done(n, len(rows))
    return out  # type: ignore[return-value]


def export_rows(results: list[dict], reviewer: str) -> pd.DataFrame:
    recs = []
    for r in results:
        d = r["draft"] or {}
        for j, it in enumerate(d.get("adapted_items", []) or [{}]):
            reuse = "; ".join(f"{a.get('field','')}:{a.get('how','')}" for a in d.get("annotation_reuse", []))
            recs.append({"source_idx": r["idx"], "variant": j, "risk": r["risk"], "annotation_reuse": reuse,
                         "status": r["status"], "reviewer": reviewer if r["status"] != "pending" else "",
                         "decision": d.get("decision", {}).get("type", ""),
                         "condition": it.get("condition", ""), "text": it.get("text", ""),
                         "options": " / ".join(map(str, it.get("options", []))),
                         "gold": it.get("gold", ""), "original": r["item"],
                         "risk_reasons": " | ".join(r["risk_reasons"]), "error": r["error"]})
    return pd.DataFrame(recs)
