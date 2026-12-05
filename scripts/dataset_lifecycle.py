"""Aggregate classified dataset use by calendar month and release age."""

import json
from collections import Counter, defaultdict
from datetime import date
from urllib.parse import urlsplit

DATASET_USE_ROLES = {
    "training": {"post-training", "transfer"},
    "evaluation": {"evaluation"},
}


def month_index(month):
    year, number = map(int, month.split("-"))
    return year * 12 + number - 1


def submission_dates(corpus, papers):
    """Read first-submission dates for the exact versions in the survey."""
    versions = {paper["version"] for paper in papers}
    published = {}
    for year in sorted({paper["month"][:4] for paper in papers}):
        with (corpus / f"{year}.jsonl").open() as rows:
            for line in rows:
                paper = json.loads(line)
                version = paper["version"]
                if version in versions:
                    if version in published:
                        raise ValueError(f"Duplicate corpus version: {version}")
                    published[version] = date.fromisoformat(paper["published"][:10])
    return published


def lifecycle_series(populations, coverage, counts, released, months):
    release_index = month_index(released[:7])
    observed = [month for month in months if month_index(month) >= release_index]
    rows = []
    for index, month in enumerate(observed):
        window = observed[max(0, index - 2):index + 1]
        usable = all(coverage.get(candidate, 0) for candidate in window)
        rows.append({
            "month": month,
            "age": month_index(month) - release_index,
            "papers": counts[month] if coverage.get(month) else None,
            "population": populations[month] if coverage.get(month) else None,
            "window_months": len(window),
            "window_papers": sum(counts[m] for m in window) if usable else None,
            "window_population": sum(populations[m] for m in window) if usable else None,
        })
    return rows


def summarize_lifecycle(survey, releases, published):
    coverage = {month: row["papers_scanned"] for month, row in survey["monthly"].items()
                if row["papers_scanned"]}
    start, through = min(coverage), max(coverage)
    months = [f"{n // 12:04d}-{n % 12 + 1:02d}" for n in range(month_index(start), month_index(through) + 1)]
    datasets = survey["datasets"]
    release_dates = {}
    for dataset, release in releases.items():
        source = urlsplit(release["source"])
        if dataset not in datasets:
            continue
        if source.scheme != "https" or not source.hostname:
            raise ValueError(f"Invalid dataset release source: {dataset}")
        release_dates[dataset] = date.fromisoformat(release["released"])

    populations = {role: Counter() for role in DATASET_USE_ROLES}
    counts = {role: defaultdict(Counter) for role in DATASET_USE_ROLES}
    exclusions = {role: Counter() for role in DATASET_USE_ROLES}
    seen = set()
    for paper in survey["papers"]:
        version, month = paper["version"], paper["month"]
        paper_id = version.split("v", 1)[0]
        submitted = published.get(version)
        if paper_id in seen or submitted is None or submitted.isoformat()[:7] != month or month not in coverage:
            raise ValueError(f"Invalid, missing or duplicate dataset survey paper date: {version}")
        seen.add(paper_id)
        for role, decisions in DATASET_USE_ROLES.items():
            used = [dataset for dataset, stages in paper["datasets"].items() if decisions.intersection(stages)]
            if used:
                populations[role][month] += 1
            for dataset in used:
                if dataset not in release_dates:
                    exclusions[role]["undated"] += 1
                elif paper_id in releases[dataset]["intro_paper_ids"]:
                    exclusions[role]["introduction"] += 1
                elif submitted < release_dates[dataset]:
                    exclusions[role]["pre_release"] += 1
                else:
                    counts[role][dataset][month] += 1

    series = {}
    for dataset in release_dates:
        release = releases[dataset]
        series[dataset] = {
            "label": datasets[dataset]["label"],
            "basis": "Introducing paper (first arXiv submission)",
            **release,
            "roles": {
                role: lifecycle_series(populations[role], coverage, counts[role][dataset],
                                       release["released"], months)
                for role in DATASET_USE_ROLES
            },
        }

    return {
        "schema": 1,
        "source_database_sha256": survey["source_database_sha256"],
        "corpus_start": start,
        "through": through,
        "datasets": series,
        "undated": [entry["label"] for dataset, entry in datasets.items() if dataset not in series],
        "exclusions": exclusions,
    }
