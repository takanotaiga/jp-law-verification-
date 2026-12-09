from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import unittest

from jplaw.citation_probability import (
    annotation_spans, draw, evaluate, match_predictions, title_number_alternatives, weighted_totals, wilson,
)
from jplaw.source import json_bytes


SAMPLE = Path("evidence/citation-probability-sample.json")
LABELS = Path("evidence/citation-probability-annotations.json")
REPORT = Path("evidence/citation-probability-evaluation.json")


class CitationProbabilityTests(unittest.TestCase):
    def test_maximum_matching_never_credits_one_prediction_twice(self):
        gold = [(0, 2), (3, 5)]
        broad = (0, 5, "broad", "source")
        narrow = (0, 2, "narrow", "source")
        self.assertEqual(len(match_predictions(gold, [broad])), 1)
        self.assertEqual(match_predictions(gold, [broad, narrow]), {0: 1, 1: 0})
        with self.assertRaisesRegex(ValueError, "out-of-order"):
            list(annotation_spans("前条と前項", ["前項", "前条"], "reversed"))

    def test_secondary_number_match_preserves_literal_score(self):
        text = "信託業法（平成十六年法律第百五十四号）の施行の日"
        gold = list(annotation_spans(text, ["信託業法"], "standalone"))
        number = title_number_alternatives(text, gold)[0][0]
        self.assertEqual(text[slice(*number)], "平成十六年法律第百五十四号")
        predictions = [(*number, text[slice(*number)], "law-identified")]
        self.assertEqual(match_predictions(gold, predictions), {})
        self.assertEqual(match_predictions(gold, predictions, {0: [number]}), {0: 0})
        self.assertEqual(title_number_alternatives(text.replace("（", "及"), gold), {})

    def test_population_weights_not_raw_pooling_and_zero_error_has_uncertainty(self):
        groups = {"rare": [(1, 0, 0), (1, 1, 0)], "common": [(0, 0, 1), (0, 0, 1)]}
        self.assertEqual(weighted_totals(groups, {"rare": 10, "common": 90}), [10, 5, 90])
        low, high = wilson(0, 18)
        self.assertAlmostEqual(low, 0)
        self.assertGreater(high, 0.1)

    def test_frozen_sample_is_bound_to_the_evaluation(self):
        sample = json.loads(SAMPLE.read_bytes())
        labels = json.loads(LABELS.read_bytes())
        report = json.loads(REPORT.read_bytes())
        self.assertEqual(sample["rows"].keys(), labels.keys())
        self.assertEqual(sample["rows"].keys(), report["rows"].keys())
        self.assertEqual(report["inputs"], {"sample": sha256(SAMPLE.read_bytes()).hexdigest(),
                                            "annotations": sha256(LABELS.read_bytes()).hexdigest()})
        self.assertEqual(len(sample["rows"]), 88)
        self.assertEqual(sum(len(row) for row in labels.values()), 136)
        self.assertEqual(sum(sample["population"].values()), 2184745)
        for identifier, row in sample["rows"].items():
            list(annotation_spans(row["text"], labels[identifier], identifier))
            self.assertIn(row["revision"], sample["audited_sources"])
        self.assertEqual(report["adjacent_law_number_sensitivity"]["additional_matches"], 6)

    @unittest.skipUnless(os.environ.get("JPLAW_CORPUS_INTEGRATION") == "1", "requires full index and source archive")
    def test_full_population_resampling_source_audit_and_scoring(self):
        with sqlite3.connect(Path("data/law.db").resolve().as_uri() + "?mode=ro", uri=True) as database:
            sample = draw(Path("data"), database)
            self.assertEqual(json_bytes(sample), SAMPLE.read_bytes())
            report = evaluate(database, sample, json.loads(LABELS.read_bytes()))
            report["inputs"] = {"sample": sha256(SAMPLE.read_bytes()).hexdigest(),
                                "annotations": sha256(LABELS.read_bytes()).hexdigest()}
            self.assertEqual(json_bytes(report), REPORT.read_bytes())


if __name__ == "__main__":
    unittest.main()
