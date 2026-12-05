"""Scan every cached cs.RO PDF extract in the catalog's source Volumes."""

import sqlite3
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from functools import partial
from pathlib import Path

import modal

from mentions.dataset_survey import BASE_VOLUME, catalog_records, scanner_sha256, write_result
from mentions.llm_survey import DEFAULT_MODEL, database_sha256
from mentions.paths import data_dir, output_dir

app = modal.App("robotics-research-dataset-survey")
image = modal.Image.debian_slim(python_version="3.12").add_local_python_source("mentions")
CACHE_VOLUME = "robotics-research-dataset-survey"


def restore_cache(volume, cache):
    if cache.is_file():
        return
    if not any(entry.path.lstrip("/") == cache.name for entry in volume.iterdir("/")):
        return
    temporary = cache.with_suffix(".part")
    with temporary.open("wb") as handle:
        for chunk in volume.read_file(cache.name):
            handle.write(chunk)
    temporary.replace(cache)


def save_cache(volume, cache):
    if not cache.is_file():
        return
    with closing(sqlite3.connect(cache)) as db:
        if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("Dataset decision cache failed its integrity check")
    with volume.batch_upload(force=True) as upload:
        upload.put_file(cache, "/" + cache.name)


@app.function(image=image, cpu=1, memory=2048, timeout=3600, region="us-east")
def scan(records: list[dict], catalog_hash: str) -> bytes:
    from mentions.dataset_survey import encode_shard

    return encode_shard(records, Path("/papers"), catalog_hash)


@app.local_entrypoint()
def main(database: str = "", scan_only: bool = False, model: str = DEFAULT_MODEL,
         concurrency: int = 8, persist_cache: bool = False):
    if not 1 <= concurrency <= 16:
        raise ValueError("concurrency must be between 1 and 16")
    data = data_dir()
    catalog = Path(database) if database else data / "dataset-catalog.sqlite"
    if not catalog.is_file() and not database:
        print("Downloading the cumulative catalog from Modal", flush=True)
        volume = modal.Volume.from_name(BASE_VOLUME)
        temporary = catalog.with_suffix(".part")
        with temporary.open("wb") as handle:
            for chunk in volume.read_file("catalog.sqlite"):
                handle.write(chunk)
        temporary.replace(catalog)

    catalog_hash = database_sha256(catalog)
    records = catalog_records(catalog)
    groups = defaultdict(list)
    for row in records:
        groups[row["volume"]].append(row)
    shard_dir = data / "dataset-survey" / catalog_hash / scanner_sha256()
    shard_dir.mkdir(parents=True, exist_ok=True)

    def batch_scan(batch):
        volume, batch_rows, destination = batch
        if not destination.exists():
            source = modal.Volume.from_name(volume).with_mount_options(read_only=True)
            result = scan.with_options(volumes={"/papers": source}).remote(batch_rows, catalog_hash)
            temporary = destination.with_suffix(".part")
            temporary.write_bytes(result)
            temporary.replace(destination)
        return destination

    batches = []
    for volume, rows in sorted(groups.items()):
        for start in range(0, len(rows), 550):
            path = shard_dir / f"dataset-{len(batches):03}.json.gz"
            batches.append((volume, rows[start:start + 550], path))
    print(f"Scanning {len(records):,} papers across {len(groups)} source Volumes", flush=True)
    with ThreadPoolExecutor(max_workers=12) as pool:
        shards = []
        for shard in pool.map(batch_scan, batches):
            shards.append(shard)
            print(f"Full-text scan shards ready: {len(shards)}/{len(batches)}", flush=True)
    cache = data / "dataset-jev.sqlite"
    cache_volume = modal.Volume.from_name(CACHE_VOLUME, create_if_missing=True) if persist_cache else None
    checkpoint = None
    if cache_volume is not None:
        restore_cache(cache_volume, cache)
        checkpoint = partial(save_cache, cache_volume, cache)
    try:
        write_result(catalog, shards, cache, output_dir() / "dataset-survey/summary.json",
                     model, concurrency, scan_only, checkpoint)
    finally:
        if checkpoint is not None:
            checkpoint()
