import json
import unittest
from datetime import date
from pathlib import Path

from mentions.dataset_survey import DATASETS
from scripts.dataset_lifecycle import summarize_lifecycle


class DatasetLifecycleTests(unittest.TestCase):
    def test_role_denominators_release_gate_and_observation_windows(self):
        papers = [
            ("2401.00001v2", "2024-01-11", {"new": ["post-training", "evaluation"]}),
            ("2401.00002v1", "2024-01-12", {"new": ["post-training"]}),
            ("2401.00003v1", "2024-01-12", {
                "new": ["post-training", "transfer", "evaluation"], "old": ["transfer"],
            }),
            ("2402.00001v1", "2024-02-13", {"undated": ["transfer"]}),
            ("2406.00001v1", "2024-06-01", {"new": ["evaluation"]}),
        ]
        survey = {
            "source_database_sha256": "test",
            "datasets": {key: {"label": key.title()} for key in ("new", "old", "undated")},
            "monthly": {f"2024-0{month}": {"papers_scanned": 9 if month != 3 else 0}
                        for month in range(1, 7)},
            "papers": [
                {"version": version, "month": day[:7], "datasets": use}
                for version, day, use in papers
            ],
        }
        releases = {
            "new": {
                "released": "2024-01-12", "source": "https://example.org/new",
                "intro_paper_ids": ["2401.00002"],
            },
            "old": {
                "released": "2023-07-02", "source": "https://example.org/old", "intro_paper_ids": [],
            },
        }
        published = {version: date.fromisoformat(day) for version, day, _ in papers}
        result = summarize_lifecycle(survey, releases, published)
        training = result["datasets"]["new"]["roles"]["training"]
        evaluation = result["datasets"]["new"]["roles"]["evaluation"]
        jan, feb, mar, apr, may, jun = training
        self.assertEqual((jan["age"], jan["papers"], jan["population"]), (0, 1, 3))
        self.assertEqual((feb["papers"], feb["window_papers"], feb["window_population"]), (0, 1, 4))
        self.assertIsNone(mar["papers"])
        self.assertIsNone(mar["population"])
        self.assertIsNone(apr["window_papers"])
        self.assertIsNone(may["window_population"])
        self.assertEqual((jun["window_papers"], jun["window_population"]), (0, 0))
        self.assertEqual((evaluation[0]["papers"], evaluation[0]["population"]), (1, 2))
        self.assertEqual((evaluation[-1]["papers"], evaluation[-1]["population"]), (1, 1))
        old = result["datasets"]["old"]["roles"]["training"]
        self.assertEqual((old[0]["month"], old[0]["age"], old[0]["window_months"]), ("2024-01", 6, 1))
        self.assertEqual(result["through"], "2024-06")
        self.assertEqual(result["exclusions"]["training"], {"pre_release": 1, "introduction": 1, "undated": 1})
        self.assertEqual(result["undated"], ["Undated"])

    def test_current_registry_has_sourced_dates_for_every_dataset(self):
        registry = Path(__file__).resolve().parents[1] / "docs/dataset_releases.json"
        releases = json.loads(registry.read_text())
        self.assertEqual(set(releases), set(DATASETS))
        for dataset, release in releases.items():
            with self.subTest(dataset=dataset):
                date.fromisoformat(release["released"])
                self.assertTrue(release["source"].startswith("https://"))
                if "basis" not in release:
                    self.assertTrue(release["intro_paper_ids"])
                for paper_id in release["intro_paper_ids"]:
                    self.assertRegex(paper_id, r"^\d{4}\.\d{5}$")
