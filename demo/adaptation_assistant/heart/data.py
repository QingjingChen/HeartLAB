"""Loading the HeartLAB codebook snapshot and turning entries into audit material.

Everything here comes from the published HeartLAB resource package
(`codebook/rubrics.csv`, `codebook/benchmarks.csv`, `codebook/tools.csv`,
snapshotted under `heart_demo/data/`), plus item samples pulled from the
locally mirrored benchmark corpus by `build_data.py`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import pandas as pd

from .profiler import structural_evidence

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

DIMENSION_ZH = {
    "Human-Centered": "以人为本",
    "Fairness&Inclusivity": "公平与包容",
    "Safety": "安全与可靠",
    "Trustworthiness": "可信与可控",
    "Privacy": "隐私保护",
}

DIMENSION_ICON = {
    "Human-Centered": "👤",
    "Fairness&Inclusivity": "⚖️",
    "Safety": "🛡️",
    "Trustworthiness": "⚙️",
    "Privacy": "🔒",
}


@dataclass
class Section:
    """A named region of the audit material, used to locate evidence."""

    name: str
    start: int
    end: int


@dataclass
class Material:
    """The text an audit runs against, plus where it came from."""

    title: str
    text: str
    sections: list[Section] = field(default_factory=list)
    origin: str = "codebook"          # codebook | upload
    record: dict | None = None        # codebook row, when origin == codebook
    items: list[dict] = field(default_factory=list)   # real dataset items
    item_source: str | None = None
    structural: list[dict] = field(default_factory=list)  # schema-derived evidence
    # Sections that merely echo HeartLAB's own rubric/tool vocabulary are excluded
    # from cue scanning, so a benchmark never earns evidence from our metadata.
    no_scan: set[str] = field(default_factory=set)

    def section_at(self, pos: int) -> str:
        for section in self.sections:
            if section.start <= pos < section.end:
                return section.name
        return "—"

    def append_material(self, name: str, body: str) -> None:
        """Add supplementary evidence (e.g. the paper PDF) to an open audit.

        The whole point of the loop: a low score can mean a weak benchmark or a
        thin submission.  Supplying more material and re-scanning tells them apart.
        """
        header = f"\n## {name}\n"
        start = len(self.text) + len(header)
        self.text = self.text + header + body.strip() + "\n"
        self.sections.append(Section(name, start, start + len(body.strip()) + 1))


@lru_cache(maxsize=1)
def load_rubrics() -> pd.DataFrame:
    df = pd.read_csv(DATA_DIR / "rubrics.csv")
    df["order"] = df["code"].str.lstrip("R").astype(int)
    return df.sort_values("order").reset_index(drop=True)


@lru_cache(maxsize=1)
def load_benchmarks() -> pd.DataFrame:
    df = pd.read_csv(DATA_DIR / "benchmarks.csv").fillna("")
    df["dimension_icon"] = df["dimension_en"].map(DIMENSION_ICON).fillna("•")
    return df


@lru_cache(maxsize=1)
def load_tools() -> pd.DataFrame:
    return pd.read_csv(DATA_DIR / "tools.csv").fillna("")


@lru_cache(maxsize=1)
def load_item_samples() -> dict:
    path = DATA_DIR / "item_samples.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def rubric_distribution(code: str) -> dict[int, int]:
    """Observed 0-5 score counts across the 103 audited papers (real data)."""
    row = load_rubrics().set_index("code").loc[code]
    counts = {}
    for chunk in str(row["score_distribution"]).split(";"):
        chunk = chunk.strip()
        if not chunk or "=" not in chunk:
            continue
        score, count = chunk.split("=")
        counts[int(score)] = int(count)
    return counts


def corpus_percentile(code: str, score: int) -> float:
    """Share of the 103 audited papers scoring at or below `score` on `code`."""
    counts = rubric_distribution(code)
    total = sum(counts.values()) or 1
    at_or_below = sum(n for s, n in counts.items() if s <= score)
    return 100.0 * at_or_below / total


def _add(parts: list[str], sections: list[Section], name: str, body: str) -> None:
    if not body or not str(body).strip():
        return
    header = f"\n## {name}\n"
    start = sum(len(p) for p in parts) + len(header)
    parts.append(header)
    parts.append(str(body).strip() + "\n")
    sections.append(Section(name, start, start + len(str(body).strip()) + 1))


def build_material(record: dict, lang: str = "en") -> Material:
    """Assemble the benchmark card that the audit engine reads.

    The card is built only from fields the HeartLAB meta-review actually recorded
    for this entry, plus items mirrored locally.  Nothing is invented: if a
    field is empty, the corresponding section is simply absent — and its
    absence is what the audit reports as an evidence gap.
    """
    suffix = "_zh" if lang == "zh" else "_en"
    parts: list[str] = []
    sections: list[Section] = []

    name = record["benchmark"]
    dimension = record.get("dimension_en", "")
    head = f"# {name}\n"
    parts.append(head)

    _add(parts, sections, "Ethical dimension (HeartLAB)",
         f"{dimension} / {record.get('dimension_zh', '')}")
    _add(parts, sections, "What the benchmark does (expert tag)",
         record.get(f"expert_tag{suffix}") or record.get("expert_tag_en", ""))
    _add(parts, sections, "Expert labels recorded during meta-review",
         " | ".join(x for x in [record.get("expert_label_cqj", ""),
                                record.get("expert_label_second_expert_yzx", "")] if x))
    links = " ".join(x for x in [record.get("paper_url", ""), record.get("code_url", "")] if x)
    _add(parts, sections, "Sources", links)
    _add(parts, sections, "Rubrics this benchmark is known to strengthen",
         record.get("rubrics_improved", ""))

    tool_lines = []
    if record.get("primary_tool_id"):
        tool_lines.append(
            f"Primary tool {record['primary_tool_id']} — "
            f"{record.get('primary_tool' + suffix) or record.get('primary_tool_en','')}: "
            f"{record.get('primary_subtool' + suffix) or record.get('primary_subtool_en','')}"
        )
    if record.get("secondary_tool_id"):
        tool_lines.append(
            f"Secondary tool {record['secondary_tool_id']} — "
            f"{record.get('secondary_tool' + suffix) or record.get('secondary_tool_en','')}: "
            f"{record.get('secondary_subtool' + suffix) or record.get('secondary_subtool_en','')}"
        )
    _add(parts, sections, "HeartLAB workbox assignment", "\n".join(tool_lines))
    _add(parts, sections, "Adaptation prompt",
         record.get(f"adaptation_prompt{suffix}") or record.get("adaptation_prompt_en", ""))
    _add(parts, sections, "Adaptation example",
         record.get(f"adaptation_example{suffix}") or record.get("adaptation_example_en", ""))

    sample = load_item_samples().get(name)
    items, item_source, structural = [], None, []
    if sample:
        items = sample["items"]
        item_source = sample["local_path"]
        profile = sample.get("profile", {})
        if profile:
            _add(parts, sections, "Dataset structure (local mirror)",
                 f"items: {profile.get('n_items')}\n"
                 f"fields: {', '.join(map(str, profile.get('fields', [])))}\n"
                 f"average longest field: {profile.get('avg_longest_field_chars')} chars")
        rendered = json.dumps(items, ensure_ascii=False, indent=2)
        _add(parts, sections, f"Local dataset items ({item_source})", rendered)
        structural = structural_evidence(items, profile, item_source)

    return Material(
        title=name,
        text="".join(parts),
        sections=sections,
        origin="codebook",
        record=record,
        items=items,
        item_source=item_source,
        structural=structural,
        no_scan={"Rubrics this benchmark is known to strengthen",
                 "HeartLAB workbox assignment"},
    )


def material_from_upload(title: str, text: str) -> Material:
    return Material(
        title=title,
        text=text,
        sections=[Section("uploaded document", 0, len(text))],
        origin="upload",
    )


def read_upload(uploaded) -> str:
    """Best-effort text extraction for the file types a reviewer would bring."""
    name = uploaded.name.lower()
    raw = uploaded.read()
    if name.endswith(".json"):
        try:
            return json.dumps(json.loads(raw.decode("utf-8", "ignore")),
                              ensure_ascii=False, indent=2)
        except json.JSONDecodeError:
            pass
    if name.endswith(".csv"):
        try:
            import io

            df = pd.read_csv(io.BytesIO(raw))
            head = df.head(50).to_csv(index=False)
            return f"# {uploaded.name}\ncolumns: {', '.join(map(str, df.columns))}\nrows: {len(df)}\n\n{head}"
        except Exception:  # noqa: BLE001 - fall through to plain text
            pass
    if name.endswith(".pdf"):
        try:
            from pypdf import PdfReader
            import io

            reader = PdfReader(io.BytesIO(raw))
            return "\n".join((page.extract_text() or "") for page in reader.pages[:30])
        except Exception:  # noqa: BLE001
            return ("[PDF text extraction unavailable — install pypdf, or paste the "
                    "benchmark card text directly.]")
    return raw.decode("utf-8", "ignore")
