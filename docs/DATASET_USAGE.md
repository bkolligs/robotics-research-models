# Dataset usage survey

The roundup’s **Datasets** tab shows stacked monthly counts or shares for every
tracked dataset. Choose full-text mentions, training use, or evaluation use.
Rankings and period counts link to the evidence in individual papers.
**Policy & Architecture** shows the model, baseline, and architecture analyses.

## Corpus and evidence

The survey scans the cached full text of every successfully scanned `cs.RO`
paper in the selected catalog. It uses the catalog’s source Volume for each
paper and checks for exact paper-ID coverage before exporting. Library and
benchmark names are matched against the [dataset registry](../src/mentions/dataset_survey.py).
The registry covers publicly released robot demonstrations, simulation
benchmarks and their demonstration releases, and human video, including
research releases with restricted terms. Dataset links lead to the releases
and their terms. The coverage audit added names such as `Bridge V2` and
`RoboCasa365` within their existing rows, and added rows for releases and
benchmarks such as AgiBot World, RoboMIND, BC-Z, RLBench, and Meta-World.

An alias hit gives Jev a candidate. Mentions can include citations and
benchmarks, and the complete set of named datasets depends on registry
coverage. Jev receives the paper title and up to eight full-text windows
around each dataset’s aliases, prioritizing excerpts about training and
evaluation. Each automated role requires at least 70% probability and a
selected supporting excerpt. Jev looks for the reporting authors' own data
mixture, training procedure, or evaluation results. For the original UMI
release, we also check the evidence for release-specific wording.
[Version-pinned source reviews](../src/mentions/dataset_survey.py) can
replace an automated decision after checking the original paper. The evidence
view labels these records as source reviews, and the downloadable corpus
retains the original Jev probabilities.

- **Post-training and co-training.** The authors use the data to adapt an
  existing model, train a downstream robot policy, or co-train a policy for a
  downstream robot task. Benchmark demonstrations qualify when the authors
  train on them.
- **Pretraining for downstream transfer.** The authors train a policy, reward,
  or representation on the data and use the result in a downstream robot
  task. This includes transfer from human video and training on robot
  demonstrations generated from it.
- **Evaluation.** The authors report their own evaluation on the dataset,
  its test set, or its named benchmark tasks. Evidence for both training
  and evaluation lets the same paper count in both views.

Citations, inherited checkpoint provenance, copied results, and proposed
experiments are excluded from usage. A study can run a simulator's named
tasks for evaluation. Training requires the released demonstrations or
documented derivatives of the data. A mixture and its components can each
count when the evidence names them and establishes use.

The counting unit is a versionless arXiv paper × dataset. The monthly
denominator is all successfully scanned papers that month, including papers
with no matching names. Papers are binned by first submission month and the
evidence links lead to the available scanned revision. Each paper counts once
per dataset, including when both training roles apply. The evidence chart
can filter to one role. The combined training view counts a paper only
once when both training roles qualify.

## Data characteristics

The data characteristics chart shows monthly counts or shares of qualifying
papers by collection modality, observations, and action or motion targets.
Shares divide by the distinct papers with accepted dataset use for the
selected role that month. A paper counts once for a documented characteristic
even if several datasets or training stages qualify. The shares can overlap.

[Dataset profiles](dataset_characteristics.json) document publicly available
formats and named subsets with release sources. For example, DROID's depth
comes from the raw ZED release and RH20T's tactile observations are limited
to configuration 7. A dataset can combine simulation and teleoperation,
as LIBERO does. UMI refers to handheld gripper capture. The Jev survey
tracks named public releases, including FastUMI-Data, FastUMI-100K,
ManiWAV, and Jianzhi 10K. The training and evaluation views require evidence
for a release, an explicit derivative of its recordings, or its benchmark
in evaluation.

These charts describe the data available from datasets and benchmark
releases used in the papers. They do not establish which channels each
paper fed into a model or used as supervision. The action view includes
tracked poses and human action annotations where the release provides
them as potential supervision, alongside logged robot commands. The full
profile table and monthly counts are available as JSON from the chart.

## Dataset use after release

The release-age chart follows confirmed training and evaluation separately.
Each paper counts once per dataset and role. Training combines post-training,
co-training, and pretraining for downstream transfer. The chart uses the same
classifications as the other dataset charts and rebuilds from the committed
survey and corpus during the Pages build.

[Dataset release references](dataset_releases.json) use the original paper’s
first arXiv submission or another documented public reference, such as a
dataset release announcement or conference presentation. These references
can precede the date data were downloadable. Dataset families, including
RoboCasa, RoboTwin, ManiSkill, EPIC-KITCHENS, AgiBot World, RoboMIND, and
ALOHA, use the original generation as their reference. The public subset of
Hy-UMI-10K uses the dated release announcement.

A qualifying paper’s first-submission date must fall on or after the reference
date. The registered papers introducing a dataset or tracked generation are
excluded from that dataset’s curve. Age zero is the release calendar month,
even if the released dataset was available for only part of that month. The
latest scanned text may be from a later revision, and first-submission dates
measure publication timing.

The share denominator is the distinct papers with any qualifying dataset use
in the selected role that calendar month. This population includes papers
whose dataset lacks a release reference and papers excluded from a particular
curve. Shares may overlap. A trailing three-month share pools the numerators
and denominators, and a trailing count is the monthly average over available
release-age months in that window. A window that crosses an unscanned month
has no value. A month with no qualifying papers has an undefined share.

Curves cover only scanned months on or after the release month and stop at the
latest scanned month. A curve for a pre-corpus release starts at its first
observed age. The table shows the last observed use and the newest trailing
window of paper counts. Downloadable JSON includes each release source, the
eligible counts, monthly denominators, and the number of excluded pairs.

## Historical backfill and monthly refresh

The **Dataset survey backfill** Actions workflow reads the cumulative Modal
catalog and uses the existing GitHub Actions `TYPESAFE_API_KEY`. It uploads
the coverage, summary, and corpus as the `dataset-survey` artifact for
preview. The existing monthly workflow runs the same survey on the newly
merged catalog before publishing. Both jobs share a concurrency group and
reuse the classifier checkpoint from the `robotics-research-dataset-survey`
Modal Volume. Revised evidence, classifier instructions, or model versions
generate new decisions.

The assembled `corpus.jsonl` has one line per scanned paper, including
papers with no dataset matches. Each named dataset entry contains the
per-role probabilities and any accepted evidence. The chart summary uses
the same source catalog hash and matching monthly coverage.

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
replaces the pilot in the dataset charts and writes `corpus.jsonl` next to it.
For a fresh snapshot, supply the new catalog explicitly and keep the Jev
cache to reuse unchanged decisions.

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
