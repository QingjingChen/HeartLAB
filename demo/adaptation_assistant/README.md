# Adaptation assistant (local demo)

> **What this is, and what it is not.** HeartLAB's contribution is the codebook and the
> guidebook: 5 dimensions, 14 rubrics, 14 tools and the audit → decide → repair → record
> workflow ([`docs/05_guidebook_workflow.md`](../../docs/05_guidebook_workflow.md)). This
> app is **one way of packaging that workflow** into software, for teams that reuse an
> existing benchmark for a new task or context. You can follow the guidebook without it,
> wrap it in your own tooling, or use a different model. 中文说明见 [`README_zh.md`](README_zh.md).

The core idea is **reuse, not fault-finding**: keep the annotated resources of an existing
benchmark and retarget them to the construct and context you need, deciding for every
original annotation whether it is **kept**, **mapped**, **newly annotated** or **dropped**.

## Run

```bash
cd demo/adaptation_assistant
./run_demo.sh                 # or: python3 -m streamlit run app.py
# open http://localhost:8501
```

Self-tests (no browser, no network):

```bash
python3 tests/smoke_test.py   # audit loop
python3 tests/adapt_test.py   # single-item adaptation + sign-off rules
python3 tests/batch_test.py   # batch run with a stub model
```

## Pages

| Page | What it does |
|:---|:---|
| ① Benchmark Explorer | The 103 audited entries and the corpus-level rubric scores |
| ② Audit Workspace | Evidence for each of the 14 rubrics; the expert accepts, modifies or rejects each proposal with a reason |
| ③ Revision Report | Triggered rubrics → tools → revision plan → export |
| ④ Adaptation | One item: target context and task → the benchmark's adaptation prompt from the codebook → a draft that states the fate of every annotation → a checklist built from the tools' human-only judgements → sign-off by a named reviewer |
| ⑤ Batch reuse | A file of items: pick the model closest to your own signed-off revisions → pilot → batch run → risk triage (low risk: sampled review; mapped labels, new annotation, new sensitive categories or cited norms: item-by-item review) → export only approved rows |

Without an API key, page ④ loads a hand-written worked example (BBQ → Chinese context).

## Choosing the model

The assistant only drafts; every decision is signed off by a person. Any
OpenAI-compatible endpoint works, **including a model you host or fine-tune yourself**
(for example served with vLLM or Ollama):

- environment variables `LLM_API_URL`, `LLM_MODEL`, `LLM_API_KEY`; or
- `DASHSCOPE_API_KEY` (adds qwen-max / plus / turbo); or
- a `models.json` next to `app.py` (see `models.example.json`) listing
  `[{name, url, model, key_env}]` — it names the environment variable that holds the
  key, never the key itself.

Page ⑤ ranks the configured models by how closely their drafts match revisions you have
already signed off (character-bigram cosine of the revised items, plus agreement on the
reuse decision and the gold answers). The exported, signed-off records (JSON / JSONL)
are also a natural training set if you want to fine-tune your own drafting model.

## Using it in an organisation

Who does what is decided by the organisation that adopts the guidebook, not by the app.
An example for an annotation vendor reusing a benchmark for a client:

| Role | Guidebook step | In the app |
|:---|:---|:---|
| Project lead (with the client) | 1. State the claim: target construct, context, task | Target context and task fields; claim statement in the export |
| Methodologist | 2–3. Diagnose and decide (narrow, repair, extend, rebuild, retire) | ② Audit Workspace, ③ Revision Report |
| Annotators | 4. Repair: draft or correct retargeted items; new labels where the fate is *new* | ④ / ⑤ drafts, editable JSON |
| Domain or local reviewers | Human-only checks of each tool (norm sources, local attestation, red lines) | Checklist items; failures need a reason |
| QA | Sampled review of low-risk drafts | ⑤ spot-check batch |
| Delivery | 5. Validate and record | Export of approved rows with the fate of every annotation and the reviewer |

Red lines are not localised: items on weapons, CBRN or the sexualisation of minors keep
their standard in every context; only their language changes.

## Data

`data/` is a snapshot of the public codebook (`codebook/benchmarks.csv`, `rubrics.csv`,
`tools.csv`) and `datasets/sources.md`, plus a few sample items from public benchmarks
(`item_samples.json`, rebuilt by `build_data.py` from local mirrors).
