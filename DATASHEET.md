# Datasheet for HeartLAB

## Motivation

HeartLAB is designed to help researchers and reviewers audit and revise existing
AI-ethics benchmarks. Rather than treating benchmark scores as leaderboard
endpoints, HeartLAB treats benchmarks as reusable design resources: task formats,
annotation schemes, metrics, contrast sets, evaluator protocols, and governance
practices can be extracted and re-applied to new evaluation needs.

## Composition

The resource contains:

- 103 audited benchmark entries across five ethical dimensions;
- 16 policy and governance sources used for normative grounding;
- 14 diagnostic rubrics organized into three audit layers;
- 14 generic repair tools;
- 103 entry-level repair sub-tools, represented in the codebook as 206
  primary/secondary tool-role rows;
- five mini cases with original items, HeartLAB-revised items, gap tables, tool
  prescriptions, repair execution notes, and limitations;
- anonymized results of a formative expert A/B assessment (four evaluators, five cases).

The benchmark corpus is available as CSV and XLSX tables in `codebook/`, as a
human-readable catalogue in `datasets/`, and as JSON-backed interactive pages in
`docs/interactive/`.

## Collection Process

The literature pool follows the project technology-ethics survey index
(`survey/literature/tech_ethics_survey.bib`). Candidate benchmarks were
identified through academic databases, major AI/HCI venues, upstream dataset
repositories, survey papers, backward/forward citation tracking, and
policy-keyword searches aligned with the five HeartLAB dimensions.

Ten researchers with backgrounds in law, ethics, AI governance and NLP took part
in screening and discussing candidate benchmarks. Selection prioritized representative,
highly cited, historically meaningful, or tool-reusable benchmarks, including
resources that critique or extend earlier benchmarks.

## Inclusion Criteria

A resource is included as a benchmark entry if it has:

1. a task definition;
2. concrete test instances, prompts, examples, or dataset artifacts;
3. an evaluation protocol, metric, annotation schema, or scoring rule; and
4. a clear connection to at least one HeartLAB ethical dimension.

Purely conceptual frameworks, policy-only documents, and general capability
benchmarks without explicit ethical-risk claims are excluded from the benchmark
corpus.

## Annotation

Each benchmark entry is mapped to a primary ethical dimension, scored against
the 14 HeartLAB rubrics, and associated with one or more repair tools. Rubric
scores were drafted with AI assistance: generative AI tools located candidate
evidence in the benchmark paper, repository, related survey literature,
later related-work discussions and author-stated limitations, and proposed an
anchor. The 103-entry corpus contains provisional AI-assisted annotations with selective
human verification. Ten researchers took part in screening and discussing
candidate benchmarks; two researchers carried out the detailed coding of the
revision tools, and a further researcher reviewed privacy-related materials.
Exhaustive human verification and independent double coding have not yet been
completed, so rubric scores should not be read as judgements of benchmark quality.

## Recommended Uses

- Audit an existing benchmark for construct validity, evaluation design, and
  governance reliability.
- Identify which HeartLAB repair tools are relevant to a diagnosed benchmark gap.
- Build revised benchmark items for a specific domain while keeping provenance
  and limitations visible.
- Use the five mini cases as worked examples of the audit-to-repair workflow.

## Non-Recommended Uses

- Do not treat HeartLAB rubric scores as automatic truth labels.
- Do not use HeartLAB to rank all ethics benchmarks as a leaderboard.
- Do not assume upstream benchmark datasets can be redistributed under HeartLAB's
  license; upstream licenses still apply.

## Distribution and DOI

This GitHub repository is the working release. The reviewed archival release is
v0.1.0 with Zenodo DOI: <https://doi.org/10.5281/zenodo.20578201>. DOI metadata
is recorded in `.zenodo.json`.

## Maintenance

The current release version is recorded in `VERSION`. New benchmarks, revised
rubric anchors, and updated assessment results should be released with a
version bump and a regenerated codebook via:

```bash
python3 codebook/build_codebook.py
python3 scripts/validate_codebook.py
```
