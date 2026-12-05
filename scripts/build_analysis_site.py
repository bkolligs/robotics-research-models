"""Build the inspection site from committed analysis exports, without raw data."""
import json
import hashlib
import os
import shutil
from collections import Counter
from pathlib import Path

from urllib.parse import urlsplit

if __package__:
    from .dataset_lifecycle import DATASET_USE_ROLES, submission_dates, summarize_lifecycle
else:
    from dataset_lifecycle import DATASET_USE_ROLES, submission_dates, summarize_lifecycle

ROOT = Path(__file__).resolve().parents[1]

def check_plot_coverage(output, summary):
    """Do not publish a new corpus alongside stale survey curves."""
    expected = {m: r['papers_scanned'] for m, r in summary['monthly'].items() if r['papers_scanned']}
    models = {m: r['any_model_papers'] for m, r in summary['monthly'].items() if r['any_model_papers']}
    architecture = json.loads((output/'architecture-survey/summary.json').read_text())
    llm = json.loads((output/'llm-survey/summary.json').read_text())
    evaluations = json.loads((output/'evaluations/summary.json').read_text())
    lifecycle = json.loads((output/'baseline-lifecycle/summary.json').read_text())
    catalog_hash = json.loads((output/'analysis_provenance.json').read_text())['database_sha256']
    if any(s.get('source_database_sha256') != catalog_hash for s in (architecture, llm, evaluations)):
        raise ValueError('Survey plots were not generated against the current catalog')
    if {r['month']: r['population'] for r in architecture['monthly']} != models:
        raise ValueError('Architecture plot does not cover the current model-paper corpus')
    if {r['month']: r['papers_scanned'] for r in llm['monthly']} != expected:
        raise ValueError('LLM plots do not cover the current scanned corpus')
    if (evaluations['monthly_population'] != expected or not evaluations['complete']
            or evaluations['papers_classified'] != sum(models.values())
            or evaluations['paper_model_pairs'] != sum(r['papers'] for r in summary['variants'])):
        raise ValueError('Evaluation plots do not cover the current model-paper corpus')
    if ({r['month']: r['scanned_papers'] for r in lifecycle['monthly_population'] if r['scanned_papers']} != expected
            or lifecycle['through'] != max(expected)):
        raise ValueError('Lifecycle plot does not cover the current scanned corpus')


def summarize_characteristics(survey, metadata):
    groups = metadata["groups"]
    profiles = {}
    for dataset, entry in survey["datasets"].items():
        profile = metadata["datasets"].get(dataset)
        if profile is None:
            continue
        for group, definition in groups.items():
            tags = profile[group]
            if len(tags) != len(set(tags)) or not set(tags) <= definition["tags"].keys():
                raise ValueError(f"Invalid {group} tags for {dataset}")
        if not profile["sources"] or any(
            urlsplit(url).scheme != "https" or not urlsplit(url).hostname
            for url in profile["sources"].values()
        ):
            raise ValueError(f"Missing or invalid release sources for {dataset}")
        profiles[dataset] = dict(profile, label=entry["label"])

    monthly = {
        role: {
            month: {"papers": 0, **{group: Counter() for group in groups}}
            for month in sorted(survey["monthly"])
        }
        for role in DATASET_USE_ROLES
    }
    for paper in survey["papers"]:
        for role, accepted in DATASET_USE_ROLES.items():
            used = [dataset for dataset, decisions in paper["datasets"].items() if accepted.intersection(decisions)]
            if not used:
                continue
            month = monthly[role][paper["month"]]
            month["papers"] += 1
            for group in groups:
                tags = {tag for dataset in used if dataset in profiles for tag in profiles[dataset][group]}
                month[group].update(sorted(tags))

    return {
        "source_database_sha256": survey["source_database_sha256"],
        "groups": groups,
        "datasets": profiles,
        "unprofiled_datasets": {
            dataset: entry["label"] for dataset, entry in survey["datasets"].items() if dataset not in profiles
        },
        "monthly": monthly,
    }


def copy_dataset_survey(output, target, summary):
    expected = {month: row['papers_scanned'] for month, row in summary['monthly'].items()
                if row['papers_scanned']}
    catalog_hash = json.loads((output/'analysis_provenance.json').read_text())['database_sha256']
    destination = target/'dataset-survey.json'
    corpus_destination = target/'dataset-corpus.jsonl'
    characteristics_destination = target/'dataset-characteristics.json'
    lifecycle_destination = target/'dataset-lifecycle.json'
    for name in ('summary.json', 'coverage.json'):
        source = output/'dataset-survey'/name
        if not source.is_file():
            continue
        dataset = json.loads(source.read_text())
        coverage = {month: row['papers_scanned'] for month, row in dataset['monthly'].items()}
        if dataset['source_database_sha256'] == catalog_hash and coverage == expected:
            if dataset.get('schema') == 2:
                corpus_source = source.with_name('corpus.jsonl')
                counts, seen = Counter(), set()
                with corpus_source.open() as rows:
                    for line in rows:
                        paper = json.loads(line)
                        if (paper['catalog_sha256'] != catalog_hash or paper['id'] in seen
                                or paper['model'] != dataset['model']):
                            raise ValueError('Dataset corpus has inconsistent source or duplicate paper IDs')
                        seen.add(paper['id'])
                        counts[paper['month']] += 1
                if counts != expected:
                    raise ValueError('Dataset corpus does not cover the current scanned corpus')
                shutil.copyfile(corpus_source, corpus_destination)
                metadata = json.loads((ROOT/'docs/dataset_characteristics.json').read_text())
                characteristics = summarize_characteristics(dataset, metadata)
                characteristics_destination.write_text(json.dumps(characteristics, ensure_ascii=False) + '\n',
                                                       encoding='utf-8')
                releases = json.loads((ROOT/'docs/dataset_releases.json').read_text())
                published = submission_dates(ROOT/'data/corpus', dataset['papers'])
                lifecycle = summarize_lifecycle(dataset, releases, published)
                lifecycle_destination.write_text(json.dumps(lifecycle, ensure_ascii=False) + '\n', encoding='utf-8')
            else:
                corpus_destination.unlink(missing_ok=True)
                characteristics_destination.unlink(missing_ok=True)
                lifecycle_destination.unlink(missing_ok=True)
            shutil.copyfile(source, destination)
            return
        print(f'Skipping dataset {name} from a different corpus snapshot')
    destination.write_text('null\n')
    corpus_destination.unlink(missing_ok=True)
    characteristics_destination.unlink(missing_ok=True)
    lifecycle_destination.unlink(missing_ok=True)


def main():
    output, site = ROOT/'output', ROOT/'site'
    summary = json.loads((output/'summary.json').read_text())
    check_plot_coverage(output, summary)
    papers = json.loads((output/'papers.json').read_text())
    if len(papers) != summary['papers_mentioning_any_tracked_variant']:
        raise ValueError('Paper inspection export does not match analysis')
    payload = dict(papers_scanned=summary['papers_scanned'],
                   any_model_papers=summary['papers_mentioning_any_tracked_variant'],
                   through=summary['months'][-1], months=summary['months'],
                   variants=[dict(r,id=r['variant_id']) for r in summary['variants']],
                   countries=[dict(r,id=r['country']) for r in summary['by_country']],
                   companies=[dict(r,id=r['company']) for r in summary['by_company']],
                   monthly={m:dict(papers=r['papers_scanned'],any=r['any_model_papers'],
                                   variants=r['variants'],countries=r['countries'],companies=r['companies'])
                            for m,r in summary['monthly'].items()})
    (site/'data').mkdir(exist_ok=True)
    (site/'data/summary.json').write_text(json.dumps(payload))
    shutil.copyfile(output/'papers.json',site/'data/papers.json')
    target=site/'analysis'
    target.mkdir(exist_ok=True)
    copy_dataset_survey(output, target, summary)
    for name in ['summary.json','analysis_provenance.json','date_diagnostics.json','mentions.png','origin.png','coverage.csv']:
        shutil.copyfile(output/name,target/name)
    for path in output.glob('*_totals.csv'):
        shutil.copyfile(path,target/path.name)
    for path in output.glob('*_monthly.csv'):
        shutil.copyfile(path,target/path.name)
    survey_source = Path(os.environ.get('ARCHITECTURE_SURVEY_OUTPUT', output/'architecture-survey'))
    survey_target = target/'architecture-survey'
    if survey_target.exists():
        shutil.rmtree(survey_target)
    if (survey_source/'summary.json').exists() and (survey_source/'monthly.csv').exists():
        survey_target.mkdir()
        shutil.copyfile(survey_source/'summary.json', survey_target/'summary.json')
        shutil.copyfile(survey_source/'monthly.csv', survey_target/'monthly.csv')
    llm_source = Path(os.environ.get('LLM_SURVEY_OUTPUT', output/'llm-survey'))
    llm_target = target/'llm-survey'
    if llm_target.exists():
        shutil.rmtree(llm_target)
    if (llm_source/'summary.json').exists() and (llm_source/'monthly.csv').exists():
        llm_target.mkdir()
        shutil.copyfile(llm_source/'summary.json', llm_target/'summary.json')
        shutil.copyfile(llm_source/'monthly.csv', llm_target/'monthly.csv')
    evaluation_source = output/'evaluations'
    if (evaluation_source/'summary.json').exists():
        evaluation_target = target/'evaluations'
        evaluation_target.mkdir(exist_ok=True)
        for name in ['summary.json', 'papers.json', 'evaluations.csv']:
            shutil.copyfile(evaluation_source/name, evaluation_target/name)
        if (evaluation_source/'audit.json').exists():
            shutil.copyfile(evaluation_source/'audit.json', evaluation_target/'audit.json')
    lifecycle_source = output/'baseline-lifecycle'
    if (lifecycle_source/'summary.json').exists():
        lifecycle = json.loads((lifecycle_source/'summary.json').read_text())
        if lifecycle['source_evaluations_sha256'] != hashlib.sha256((evaluation_source/'papers.json').read_bytes()).hexdigest():
            raise ValueError('Baseline lifecycle is stale; regenerate with uv run python -m mentions.lifecycle')
        if lifecycle['release_registry_sha256'] != hashlib.sha256((ROOT/'docs/model_releases.json').read_bytes()).hexdigest():
            raise ValueError('Lifecycle release dates changed; regenerate with uv run python -m mentions.lifecycle')
        lifecycle_target = target/'baseline-lifecycle'
        lifecycle_target.mkdir(exist_ok=True)
        for name in ['summary.json', 'monthly.csv']:
            shutil.copyfile(lifecycle_source/name, lifecycle_target/name)
    print(f'Built inspection site: {summary["papers_scanned"]:,} scanned; {len(papers):,} matching papers')

if __name__=='__main__':
    main()
