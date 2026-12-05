import json
import re
import unittest
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


class DatasetUsageTests(unittest.TestCase):
    def test_evidence_records_match_the_roundup_corpus(self):
        data = json.loads((ROOT / "site/dataset-usage.json").read_text())
        datasets = data["datasets"]
        self.assertTrue(data["papers"])
        for dataset_id, dataset in datasets.items():
            with self.subTest(dataset=dataset_id):
                self.assertRegex(dataset_id, r"^[a-z0-9-]+$")
                self.assertTrue(dataset["label"].strip())
                self.assertTrue(dataset["modality"].strip())
                url = urlsplit(dataset["url"])
                self.assertEqual(url.scheme, "https")
                self.assertTrue(url.hostname)

        papers = {}
        for paper in data["papers"]:
            version = re.fullmatch(r"(\d{4}\.\d{4,5})v[1-9]\d*", paper["version"])
            self.assertIsNotNone(version, paper)
            paper_id = version[1]
            self.assertNotIn(paper_id, papers)
            papers[paper_id] = paper
            self.assertTrue(paper["datasets"])
            for dataset_id, stages in paper["datasets"].items():
                self.assertIn(dataset_id, datasets)
                self.assertTrue(stages)
                for stage, use in stages.items():
                    self.assertIn(stage, {"post-training", "transfer"})
                    self.assertTrue(use["section"].strip())
                    self.assertTrue(use["evidence"].strip())

        unmatched = set(papers)
        for path in (ROOT / "data/corpus").glob("*.jsonl"):
            with path.open() as rows:
                for line in rows:
                    row = json.loads(line)
                    if row["id"] not in unmatched:
                        continue
                    paper = papers[row["id"]]
                    self.assertIn("cs.RO", row["categories"])
                    self.assertEqual(paper["month"], row["month"])
                    unmatched.remove(row["id"])
        self.assertFalse(unmatched)


class CorpusDatasetSurveyTests(unittest.TestCase):
    def test_audit_aliases_distinguish_releases_and_capture_benchmarks(self):
        from mentions.dataset_survey import candidate_contexts

        sample = (
            "We train on Bridge V2, BridgeData V1, and Robo Set, "
            "and evaluate on RoboCasa365, RoboTwin2.0, RLBench and Meta-World."
        )
        self.assertEqual(
            set(candidate_contexts(sample)),
            {"bridge-data-v2", "bridge-data-v1", "roboset", "robocasa", "robotwin", "rlbench", "meta-world"},
        )
        self.assertEqual(
            set(candidate_contexts("Pretraining uses EgoExo4D, EPICKitchens and REASSEMBLE [Sliwowski et al.].")),
            {"ego-exo4d", "epic-kitchens", "reassemble"},
        )
        self.assertEqual(candidate_contexts("The machine will reassemble the parts."), {})

    def test_source_reviews_apply_to_the_reviewed_paper_version_and_dataset(self):
        from mentions.dataset_survey import review_uses

        jev = {"post-training": {}, "evaluation": {}}
        self.assertEqual(review_uses("ego4d", "2412.04835v1", jev), {})
        self.assertEqual(review_uses("ego4d", "2412.04835v2", jev), jev)
        self.assertEqual(review_uses("droid", "2412.04835v1", jev), jev)
        self.assertEqual(set(review_uses("epic-kitchens", "2610.34356v2", jev)), {"transfer"})
        self.assertEqual(review_uses("fastumi-data", "2610.07922v1", jev), {})
        self.assertEqual(set(review_uses("fastumi-100k", "2610.07922v1", {})), {"transfer"})

    def test_original_umi_requires_release_specific_evidence(self):
        from mentions.dataset_survey import review_original_umi

        generic = {"post-training": {"evidence": "We train using UMI demonstrations."}}
        other_release = {"post-training": {"evidence": "We use the published UMI dataset from UMI-on-Legs."}}
        confirmed = {"post-training": {"evidence": "We use the original UMI dataset to fine-tune."}}
        self.assertEqual(review_original_umi("unreviewed", generic), {})
        self.assertEqual(review_original_umi("unreviewed", other_release), {})
        self.assertEqual(review_original_umi("unreviewed", confirmed), confirmed)
        self.assertIn("post-training", review_original_umi("2402.10329v3", {}))
        self.assertEqual(review_original_umi("2402.10329v2", {}), {})
        self.assertEqual(set(review_original_umi("2407.10353v1", generic)), {"evaluation"})
        self.assertEqual(review_original_umi("2407.10353v2", generic), {})
        self.assertEqual(set(review_original_umi("2610.37381v3", {})), {"transfer"})

    def test_full_text_scan_and_evidence_gated_classification(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import Mock

        from mentions.dataset_survey import (
            build_request, candidate_contexts, classify, encode_shard, load_candidates, summarize,
        )

        sample = "We fine-tuned the robotic policy on DROID demonstrations.\n" + "body " * 300
        sample += "\nReferences\nOpen X-\nEmbodiment: Robotics Learning Datasets and RT-X Models."
        self.assertEqual(set(candidate_contexts(sample)), {"droid", "open-x-embodiment"})
        self.assertEqual(candidate_contexts("This names androidxyz or a nondataset."), {})
        self.assertEqual(candidate_contexts("EgoDex-R supplies unrelated demonstrations."), {})
        self.assertEqual(
            set(candidate_contexts("We compare Fast-UMI, ManiWAV, and 10Kh-RealOmin-OpenData.")),
            {"fastumi-data", "maniwav", "jianzhi-10k"},
        )
        self.assertEqual(set(candidate_contexts("FastUMI-100K contains demonstrations.")), {"fastumi-100k"})
        records = [
            {"id": "1", "version": "1v1", "title": "Training with DROID", "month": "2025-01", "full_text_path": "1.txt"},
            {"id": "2", "version": "2v1", "title": "No named dataset", "month": "2025-02", "full_text_path": "2.txt"},
        ]

        def api_response(payload, key, timeout):
            assert key == "test"
            is_droid = payload["state"]["named_dataset"] == "DROID"
            return {"answers": {
                "post-training": {"noul": 0.95},
                "post-training_source": {"choice": "excerpt_1" if is_droid else "none"},
                "transfer": {"noul": 0.69},
                "transfer_source": {"choice": "excerpt_1"},
                "evaluation": {"noul": 0.98 if not is_droid else 0.3},
                "evaluation_source": {"choice": "excerpt_1" if not is_droid else "none"},
            }}

        classifier = Mock(side_effect=lambda request, key: classify(request, key, request_json=api_response))
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "1.txt").write_text(sample)
            (root / "2.txt").write_text("Full-text paper without dataset names.")
            shard = root / "dataset-000.json.gz"
            shard.write_bytes(encode_shard(records[:1], root, "hash"))
            with self.assertRaisesRegex(ValueError, "1 of 2"):
                load_candidates([shard], records, "hash")
            shard.write_bytes(encode_shard(records, root, "hash"))
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                load_candidates([shard, shard], records, "hash")
            with self.assertRaisesRegex(ValueError, "Stale"):
                load_candidates([shard], records, "different hash")
            candidates = load_candidates([shard], records, "hash")
            corpus = root / "corpus.jsonl"
            result = summarize(records, candidates, "hash", root / "cache.sqlite", "test-model",
                               "test", 2, classifier, corpus_path=corpus)
            self.assertEqual(result["monthly"]["2025-01"]["mentions"], {"droid": 1, "open-x-embodiment": 1})
            self.assertEqual(result["monthly"]["2025-02"], {"papers_scanned": 1, "mentions": {}})
            self.assertEqual(result["candidate_pairs"], 2)
            self.assertEqual(len(result["papers"]), 1)
            use = result["papers"][0]["datasets"]
            self.assertEqual(list(use["droid"]), ["post-training"])
            self.assertEqual(list(use["open-x-embodiment"]), ["evaluation"])
            self.assertEqual(result["monthly"]["2025-01"]["training"], {"droid": 1})
            self.assertEqual(result["monthly"]["2025-01"]["evaluation"], {"open-x-embodiment": 1})
            self.assertIn("fine-tuned the robotic policy", use["droid"]["post-training"]["evidence"])
            corpus_rows = [json.loads(line) for line in corpus.read_text().splitlines()]
            self.assertEqual(len(corpus_rows), 2)
            self.assertIsNone(corpus_rows[0]["datasets"]["droid"]["roles"]["transfer"]["use"])
            self.assertEqual(corpus_rows[1]["datasets"], {})
            self.assertEqual(classifier.call_count, 2)
            again = summarize(records, candidates, "hash", root / "cache.sqlite", "test-model",
                              None, 2, classifier)
            self.assertEqual(again, result)
            self.assertEqual(classifier.call_count, 2)
            self.assertIn("none", build_request(records[0], "droid", candidates["1"]["droid"], "test")["questions"]["transfer_source"]["criteria"])

            duplicate = dict(records[0], id="3", version="3v1")
            classifier.reset_mock()
            duplicated = summarize([*records, duplicate], {**candidates, "3": candidates["1"]},
                                    "hash", root / "dedup.sqlite", "test-model", "test", 2, classifier)
            self.assertEqual(classifier.call_count, 2)
            self.assertEqual(duplicated["candidate_pairs"], 4)
            self.assertEqual(duplicated["papers"][0]["datasets"], duplicated["papers"][1]["datasets"])
