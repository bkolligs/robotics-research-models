"""Audit corpus aliases and registry coverage against the same cached full texts."""
import json
import re
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import modal
from mentions.dataset_survey import catalog_records, candidate_contexts
from mentions.llm_survey import database_sha256

app = modal.App("roundup-dataset-coverage-audit")
image = modal.Image.debian_slim(python_version="3.12").add_local_python_source("mentions")

# Candidate spelling variants, not accepted attributions.
VARIANTS = {
    "open-x-embodiment": r"open[_ ]?x[_-]embodiment|openxembodiment|rt[ -]x (?:training )?(?:data|dataset)",
    "droid": r"droid_(?:100|raw|dataset|lerobot|1\.0)|distributed robot interaction (?:data|dataset)",
    "bridge-data-v2": r"bridge[ _-]*data[ _-]*v2|bridge[ _-]+v2|bridgedata[ _-]+2(?:\.0)?|bridge data version 2",
    "language-table": r"language[ _-]+table|language_table(?:_sim)?",
    "rh20t": r"rh[ _-]?20[ _-]?t(?:_[\w]+)?",
    "roboset": r"robo[ _-]?set(?:_[\w]+)?",
    "libero": r"libero[ _-]+(?:spatial|object|goal|long|10|90|plus|pro)",
    "calvin": r"calvin_(?:abc|abcd|task|dataset)[a-z_]*|calvin[ _-]+(?:abc|abcd)",
    "robocasa": r"robo[ _-]?casa[ _-]*365|robo_casa|robocasa_[\w]+",
    "robotwin": r"robo[ _-]?twin[ _-]*2(?:\.0)?|robo_twin|robotwin_[\w]+",
    "maniskill": r"mani[ _-]*skill(?:[ _-]*[23](?:\.0)?)?(?:_[\w]+)?",
    "egodex": r"ego[ _-]+dex(?![ _-]+r\b)|egodex_(?:dataset|part[1-5])",
    "ego4d": r"ego[_-]+4d|ego4d_[a-z]+",
    "ego-exo4d": r"ego[ _-]*exo[ _-]*4d(?:_[a-z]+)?",
    "epic-kitchens": r"epic[ _-]*kitchens?(?:[ _-]*(?:55|100))?|epic[ _-]?(?:55|100)",
    "hoi4d": r"hoi[ _-]+4d|hoi4d_[a-z]+",
}

# Well-defined releases and benchmark suites, similar to rows already tracked.
DISCOVERY = {
    "agibot-world": r"agibot[ _-]+world",
    "robomind": r"robo[ _-]?mind",
    "robocoin": r"robo[ _-]?coin",
    "interndata-a1": r"intern[ _-]?data[ _-]?a1",
    "bc-z": r"bc[ -]z",
    "aloha": r"(?:mobile[ -])?aloha (?:dataset|data|demonstrations)|aloha[ _-]static",
    "taco-play": r"taco[ _-]+play",
    "rlbench": r"rl[ _-]?bench",
    "meta-world": r"meta[ _-]?world",
    "simpler-env": r"simpler[ _-]?env",
    "behavior-1k": r"behaviou?r[ _-]+1k",
    "furniturebench": r"furniture[ _-]?bench",
    "roboturk": r"robo[ _-]?(?:turk|türk)",
    "berkeley-ur5": r"berkeley[ _-]+ur5(?:[ _-]+demonstrations?)?",
    "reassemble": r"reassemble[ _-]+(?:robot[ _-]+)?(?:data|dataset|benchmark)",
    "robovqa": r"robo[ _-]?vqa",
    "something-something": r"something[ _-]+something(?:[ _-]+v2)?",
    "holoassist": r"holo[ _-]?assist",
    "dobb-e": r"dobb[ _-]?e(?:[ _-]+dataset)?",
    "bridge-v1": r"bridge[ _-]*data[ _-]*v1|bridge[ _-]+v1",
}

CUE = re.compile(r"\b(?:we|our)\s+(?:further\s+|also\s+|jointly\s+|first\s+|directly\s+|then\s+)*(?:use[ds]?|train\w*|pretrain\w*|pre-train\w*|fine-tun\w*|evaluat\w*|co-train\w*|conduct\w*)\b", re.I)
ACTION = re.compile(r"\b(?:dataset|demonstrations?|trajectories|benchmark|polic(?:y|ies)|pre.train\w*|fine.tun\w*|evaluat\w*)\b", re.I)


@app.function(image=image, cpu=1, timeout=1200, region="us-east")
def audit_batch(rows):
    names = dict(VARIANTS, **DISCOVERY)
    pattern = re.compile(r"(?<![a-z0-9])(?:" + "|".join(f"(?P<{key.replace('-', '_')}>{value})" for key, value in names.items()) + r")(?![a-z0-9])", re.I)
    counts, examples = Counter(), defaultdict(list)
    watches = {}
    for paper in rows:
        text = (Path("/papers") / paper["full_text_path"]).read_text(errors="replace")
        normalized = unicodedata.normalize("NFKC", text).translate(str.maketrans("–—‐", "---"))
        covered = set(paper["covered"])
        best = {}
        for hit in pattern.finditer(normalized):
            key = hit.lastgroup.replace("_", "-")
            if key in covered:
                continue
            excerpt = " ".join(normalized[max(0, hit.start()-320):hit.end()+330].split())
            score = (4 * len(CUE.findall(excerpt)) + len(ACTION.findall(excerpt))
                     - (7 if hit.start() > len(normalized)*0.87 else 0))
            if key not in best or score > best[key][0]:
                best[key] = (score, paper["version"], paper["title"], hit.group(), excerpt)
        for key, example in best.items():
            counts[key] += 1
            if example[0] > 0:
                examples[key].append(example)
        if paper["watch"]:
            contexts = candidate_contexts(text)
            watches[paper["version"]] = {key: contexts.get(key, []) for key in paper["watch"]}
    return dict(counts), {key: sorted(value, reverse=True)[:6] for key, value in examples.items()}, watches


@app.local_entrypoint()
def main():
    repo = Path.cwd()
    catalog = repo / "data/dataset-catalog.sqlite"
    root = repo / "output/dataset-survey"
    survey = json.loads((root / "summary.json").read_text())
    if not catalog.is_file():
        with catalog.open("wb") as handle:
            for chunk in modal.Volume.from_name("robotics-research-papers").read_file("catalog.sqlite"):
                handle.write(chunk)
    assert database_sha256(catalog) == survey["source_database_sha256"]
    published = {r["id"]: r for r in map(json.loads, (root / "corpus.jsonl").open())}
    records = catalog_records(catalog)
    assert set(published) == {row["id"] for row in records}
    borderline = defaultdict(list)
    for pid, row in published.items():
        for key, decision in row["datasets"].items():
            if key not in VARIANTS:
                continue
            for role, value in decision["roles"].items():
                if not value["use"] and value["probability"] >= 0.64:
                    borderline[key, role].append((value["probability"], row["month"], pid))
    watch = defaultdict(set)
    for (key, role), values in borderline.items():
        for probability, month, pid in sorted(values, reverse=True)[:3]:
            watch[pid].add(key)
    groups = defaultdict(list)
    for row in records:
        groups[row["volume"]].append(dict(row, covered=list(published[row["id"]]["datasets"]), watch=sorted(watch[row["id"]])))
    batches = [(volume, rows[i:i+550]) for volume, rows in groups.items() for i in range(0,len(rows),550)]
    counts, examples, watches = Counter(), defaultdict(list), {}
    def run(batch):
        volume, rows = batch
        mount = modal.Volume.from_name(volume).with_mount_options(read_only=True)
        return audit_batch.with_options(volumes={"/papers": mount}).remote(rows)
    print(f"Auditing {len(records):,} full texts across {len(batches)} batches; reading context for {len(watch)} borderline papers.", flush=True)
    with ThreadPoolExecutor(max_workers=12) as pool:
        for i, (batch_counts, batch_examples, batch_watches) in enumerate(pool.map(run, batches), 1):
            counts.update(batch_counts)
            for key, sample in batch_examples.items():
                examples[key].extend(sample)
            watches.update(batch_watches)
            if i % 12 == 0 or i == len(batches):
                print(f"{i}/{len(batches)} batches complete", flush=True)
    destination = repo / "other-dataset-scan.json"
    destination.write_text(json.dumps({
        "scanned": len(records), "counts": dict(counts),
        "examples": {key: sorted(value, reverse=True)[:18] for key, value in examples.items()},
        "borderline": {f"{key}/{role}": len(value) for (key,role), value in borderline.items()},
        "watches": watches,
    }, ensure_ascii=False))
    print(destination)
