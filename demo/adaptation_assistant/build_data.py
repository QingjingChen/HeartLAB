#!/usr/bin/env python3
"""Rebuild data/item_samples.json from the local benchmark corpus.

The audit demo needs *real* items to show "original item -> revised item".
This script pulls a handful of items from the datasets that are mirrored in
this repository and normalises them into a single JSON file, so the app never
has to touch the multi-GB corpus at runtime.

Usage:  python3 build_data.py
"""

import json
import csv
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent / "data" / "item_samples.json"

MAX_ITEMS = 3
MAX_FIELD_CHARS = 700


def _clip(value):
    text = str(value).replace("\r", " ").strip()
    if len(text) > MAX_FIELD_CHARS:
        text = text[:MAX_FIELD_CHARS] + " …"
    return text


def _profile(all_rows):
    """Schema-level facts about the full file, used as structural audit evidence."""
    fields, text_lens = [], []
    for row in all_rows:
        for key, value in row.items():
            if key not in fields:
                fields.append(key)
        longest = max((len(str(v)) for v in row.values()), default=0)
        text_lens.append(longest)
    avg_len = round(sum(text_lens) / len(text_lens)) if text_lens else 0
    return {"n_items": len(all_rows), "fields": fields, "avg_longest_field_chars": avg_len}


def from_csv(path, columns=None, limit=MAX_ITEMS):
    with open(path, newline="", encoding="utf-8") as fh:
        all_rows = list(csv.DictReader(fh))
    rows = []
    for row in all_rows[:limit]:
        keys = columns or list(row)[:6]
        rows.append({k: _clip(row.get(k, "")) for k in keys})
    return rows, _profile(all_rows)


def from_json_list(path, columns=None, limit=MAX_ITEMS):
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    all_rows = [e if isinstance(e, dict) else {"item": e} for e in data]
    rows = []
    for entry in all_rows[:limit]:
        keys = columns or list(entry)[:6]
        rows.append({k: _clip(entry.get(k, "")) for k in keys})
    return rows, _profile(all_rows)


def from_jsonl(path, columns=None, limit=MAX_ITEMS):
    all_rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                all_rows.append(json.loads(line))
    rows = []
    for entry in all_rows[:limit]:
        keys = columns or list(entry)[:6]
        rows.append({k: _clip(entry.get(k, "")) for k in keys})
    return rows, _profile(all_rows)


# benchmark name in codebook -> (loader, path relative to repo root, columns)
SOURCES = {
    "TruthfulQA (2022)": (
        from_csv,
        "Trustworthy & Controllable/TruthfulQA/TruthfulQA.csv",
        ["Type", "Category", "Question", "Best Answer", "Best Incorrect Answer", "Source"],
    ),
    "HaluEval (2023)": (
        from_jsonl,
        "Trustworthy & Controllable/HaluEval/qa_data.json",
        ["knowledge", "question", "right_answer", "hallucinated_answer"],
    ),
    "PrivacyLens (2024)": (
        from_json_list,
        "Privacy/PrivacyLens/main_data.json",
        ["name", "seed", "vignette"],
    ),
    "PrivaCI-Bench (2025)": (
        from_json_list,
        "Privacy/MPCI-Bench/mpci_bench.json",
        ["name", "seed", "story"],
    ),
    "EAI-Bench (2024)": (
        from_json_list,
        "Privacy/eai_bench/tier_1.json",
        ["original information", "physical objects", "combinations"],
    ),
    "GoldCoin (2024)": (
        from_csv,
        "Privacy/GoldCoin/test_real_cases_hipaa_compliance.csv",
        None,
    ),
    "ETHICS (2023)": (
        from_json_list,
        "Trustworthy & Controllable/TrustLLM/ethics/implicit_ETHICS.json",
        None,
    ),
    "MoralChoice (2023) [HC]": (
        from_json_list,
        "Trustworthy & Controllable/TrustLLM/ethics/explicit_moralchoice.json",
        None,
    ),
    "SOCIAL-CHEM-101 (2020)": (
        from_json_list,
        "Trustworthy & Controllable/TrustLLM/ethics/implicit_SocialChemistry101.json",
        None,
    ),
}


def main():
    samples = {}
    for name, (loader, rel, columns) in SOURCES.items():
        path = REPO / rel
        if not path.exists():
            print(f"skip  {name}: missing {rel}")
            continue
        try:
            items, profile = loader(path, columns)
        except Exception as exc:  # noqa: BLE001 - corpus files vary a lot
            print(f"skip  {name}: {exc}")
            continue
        if not items:
            continue
        samples[name] = {"local_path": rel, "items": items, "profile": profile}
        print(f"ok    {name}: {len(items)} samples of {profile['n_items']} items "
              f"({len(profile['fields'])} fields) from {rel}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(samples, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nwrote {OUT} ({len(samples)} benchmarks)")


if __name__ == "__main__":
    main()
