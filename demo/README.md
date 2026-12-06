# HeartLAB Demo

Two demos ship with HeartLAB. The **interactive site** below walks through the codebook and the guidebook in the browser. The **adaptation assistant** ([`adaptation_assistant/`](adaptation_assistant/)) is a local app that packages the reuse workflow---audit, adapt an item, batch-reuse a dataset with human sign-off---for one kind of use. Neither is the toolkit itself: the codebook and the guidebook are, and an organisation can follow them with or without these demos.

The interactive HeartLAB demo now lives **inside this repository** as a static
GitHub-Pages site — no separate backend or repo needed.

## 🌐 Try it

**Live**: [https://qingjingchen.github.io/HeartLAB/interactive/](https://qingjingchen.github.io/HeartLAB/interactive/)

**Source**: [`docs/interactive/`](../docs/interactive/) — vanilla HTML + JS + JSON,
no build step. To run locally:

```bash
cd docs/interactive
python3 -m http.server 8000
# then visit http://localhost:8000
```

## 🗺 What you get

The site walks you through HeartLAB end to end:

| Stage | Page | What it shows |
|:---|:---|:---|
| **Overview** | `index.html` | Architecture: bench corpus → diagnosis → repair → examples |
| **A · Scope** | `dimensions.html` | 5 ethical dimensions × 18 policy sources; coverage matrix |
| **B · Diagnose** | `rubrics.html` | 14 calibrated rubrics with v2 anchors + bench examples per score |
| **C · Repair** | `tools.html` / `benches.html` / `rubric_matrix.html` | 14 generic tools, 103 specific sub-tools, Gap → Tool workflow |
| **D · Apply** | `mini_cases.html` | 5 worked before/after revision examples |

## 📦 Where the data comes from

All data on the site is loaded from JSON files under `docs/interactive/data/`,
themselves derived from the master codebook `codebook/heart_codebook.xlsx`.
Nothing is generated at runtime.

| Codebook source | Site JSON |
|:---|:---|
| `codebook/benchmarks.csv` | `data/bench_map.json` |
| `codebook/rubrics.csv` | `data/rubrics_full.json` |
| `codebook/tools.csv` | `data/t_tools.json` |
| `datasets/sources.md` | `data/bench_urls.json` (paper / code / mirror links) |

If you change the codebook, regenerate the JSONs and commit both — the site
is intentionally static.

## 🧩 Adaptation assistant (local app)

[`adaptation_assistant/`](adaptation_assistant/) is a Streamlit app for reusing an
existing benchmark's annotated items for a new task or context. It drafts retargeted
items with any OpenAI-compatible model (including one you host or fine-tune), states
for every original annotation whether it is kept, mapped, newly annotated or dropped,
and accepts a revision only after a named reviewer has decided every human-only check.
It is one packaging of the guidebook workflow, not a requirement for using HeartLAB; see
its README for running it and for an example of how an annotation team can divide the
steps.

```bash
cd demo/adaptation_assistant && ./run_demo.sh   # http://localhost:8501
```
