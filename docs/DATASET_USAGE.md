# Dataset usage survey

The roundup’s **Datasets** tab shows monthly mention and training-use shares,
ranks datasets by the number of papers using them, and links period counts to
the evidence in individual papers. **Policy & Architecture** shows the model,
baseline, and architecture analyses.

## Corpus and evidence

The survey scans the cached full text of every successfully scanned `cs.RO`
paper in the selected catalog. It uses the catalog’s source Volume for each
paper and checks for exact paper-ID coverage before exporting. Library and
benchmark names are matched against the [dataset registry](../src/mentions/dataset_survey.py).
The registry covers publicly released robot demonstrations, simulated
demonstrations, and human video, including research releases with restricted
terms. Dataset links lead to the releases and their terms. New dataset names
and aliases can be added to the registry.

An alias hit gives Jev a candidate. Mentions can include citations and
benchmarks, and the complete set of named datasets depends on registry
coverage. Jev receives the paper title and up to eight full-text windows
around each dataset’s aliases, prioritizing excerpts with training language.
A training role requires at least 70% probability and a selected supporting
excerpt.

- **Post-training and co-training.** The authors use the data to adapt an
  existing model, train a downstream robot policy, or co-train a policy for a
  downstream robot task. Benchmark demonstrations qualify when the authors
  train on them.
- **Pretraining for downstream transfer.** The authors train a policy, reward,
  or representation on the data and use the result in a downstream robot
  task. This includes transfer from human video and training on robot
  demonstrations generated from it.

Evaluation-only use, citations, inherited checkpoint provenance, copied
results, and proposed experiments are excluded. A mixture and its components
can each count when the evidence names them and establishes use.

The counting unit is a versionless arXiv paper × dataset. The monthly
denominator is all successfully scanned papers that month, including papers
with no matching names. Papers are binned by first submission month and the
evidence links lead to the available scanned revision. Each paper counts once
per dataset, including when both training roles apply. The evidence chart
can filter to one training role.

## Run and preview

Use the Modal launcher to download the cumulative catalog and scan the
Volumes referenced by it. Pass `--database PATH` to select a particular
catalog snapshot.

```bash
uv run --no-sync modal run scripts/modal_dataset_survey.py --scan-only
```

This saves gzipped evidence shards in `data/dataset-survey/` and writes
`output/dataset-survey/coverage.json`. The preview can show full-corpus
mention trends alongside the [manual training-use pilot](../site/dataset-usage.json)
while Jev classification is pending. The pilot counts are illustrative and
its review coverage varies across datasets and years.

With `TYPESAFE_API_KEY` configured, run the same command without
`--scan-only`. It reuses the completed full-text shards and checkpoints Jev
decisions in `data/dataset-jev.sqlite` keyed by evidence, instructions, and
model. A complete run writes `output/dataset-survey/summary.json`, which
replaces the pilot in the dataset charts. For a fresh snapshot, supply the
new catalog explicitly and keep the Jev cache to reuse unchanged decisions.

To classify already downloaded shards without launching Modal, use:

```bash
uv run --no-sync python -m mentions.dataset_survey --shards PATH_TO_SCAN_SHARDS
```

Build the existing site locally and open `/#datasets` in the preview.

```bash
uv run --no-sync python scripts/build_analysis_site.py
uv run --no-sync python -m http.server 8765 --directory site
```

The site build uses dataset survey artifacts whose catalog hash and monthly
coverage match the published analysis snapshot.
