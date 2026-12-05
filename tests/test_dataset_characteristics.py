import json
import unittest
from pathlib import Path

from mentions.dataset_survey import DATASETS
from scripts.build_analysis_site import summarize_characteristics

ROOT = Path(__file__).resolve().parents[1]
METADATA = json.loads((ROOT / "docs/dataset_characteristics.json").read_text())


class DatasetCharacteristicsTests(unittest.TestCase):
    def test_monthly_shares_keep_roles_separate_and_count_each_paper_once(self):
        survey = {
            "source_database_sha256": "catalog",
            "datasets": {
                dataset: {"label": DATASETS[dataset][0]} for dataset in ("droid", "rh20t", "umi")
            } | {"unprofiled": {"label": "New dataset"}},
            "monthly": {"2025-01": {}, "2025-02": {}},
            "papers": [
                {"month": "2025-01", "datasets": {
                    "droid": {"post-training": {}, "evaluation": {}},
                    "rh20t": {"post-training": {}, "transfer": {}},
                }},
                {"month": "2025-01", "datasets": {
                    "umi": {"transfer": {}}, "unprofiled": {"evaluation": {}},
                }},
            ],
        }
        result = summarize_characteristics(survey, METADATA)
        training, evaluation = (result["monthly"][role]["2025-01"] for role in ("training", "evaluation"))
        self.assertEqual(training["papers"], 2)
        self.assertEqual(training["collection"], {"teleop": 1, "umi": 1})
        self.assertEqual(training["observations"]["rgb"], 2)
        self.assertEqual(training["observations"]["force-torque"], 1)
        self.assertEqual(training["actions"]["end-effector"], 2)
        self.assertEqual(evaluation["papers"], 2)
        self.assertEqual(evaluation["collection"], {"teleop": 1})
        self.assertNotIn("force-torque", evaluation["observations"])
        self.assertEqual(result["monthly"]["training"]["2025-02"]["papers"], 0)
        self.assertEqual(result["unprofiled_datasets"], {"unprofiled": "New dataset"})

    def test_current_dataset_profiles_use_documented_tags(self):
        self.assertEqual(set(METADATA["datasets"]), set(DATASETS))
        survey = {
            "source_database_sha256": "catalog",
            "datasets": {key: {"label": row[0]} for key, row in DATASETS.items()},
            "monthly": {},
            "papers": [],
        }
        self.assertEqual(summarize_characteristics(survey, METADATA)["unprofiled_datasets"], {})
