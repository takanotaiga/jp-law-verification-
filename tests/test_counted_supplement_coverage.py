from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import unittest

from jplaw.analyze import json_text
from jplaw.counted_supplement_coverage import evaluate
from jplaw.source import json_bytes


class CountedSupplementCoverageTests(unittest.TestCase):
    def setUp(self):
        evidence = json.loads(Path("evidence/counted-supplement-publication.json").read_bytes())
        self.observation = evidence["projections"][0]
        row = {**self.observation["reference"], "legal_applicability": "unverified",
               "xml_observation": {"status": "counted-relative-insufficient-siblings"},
               "source_hint": {"law_number_key": "平成29年法律第36号"}}
        self.receipt = (json_text(row) + "\n").encode()
        self.hash = sha256(self.receipt).hexdigest()
        self.census = json_bytes({"asof": "2026-12-08", "output_receipt_sha256": self.hash, "references": 1})
        self.bound = {"supplement_report_sha256": sha256(self.census).hexdigest(),
                      "supplement_receipt_sha256": self.hash}

    def test_exact_publication_locator_reconciles_to_one_withheld_source(self):
        report = json_bytes({**self.bound, "projections": [self.observation]})
        result = evaluate(self.census, BytesIO(self.receipt), [("publication", report)])
        self.assertEqual(result["publication_compared"], 1)
        self.assertEqual(result["publication_pending"], 0)
        self.assertEqual(result["legal_applicability"], "unverified")
        self.assertEqual(result["publication_statuses"], {"extract-omits-original-targets": 1})

    def test_invented_source_hash_or_double_count_is_rejected(self):
        altered = {**self.observation, "reference": {**self.observation["reference"], "source_sha256": "1" * 64}}
        for observations in ([altered], [self.observation, self.observation]):
            with self.subTest(observations=len(observations)):
                report = json_bytes({**self.bound, "projections": observations})
                with self.assertRaisesRegex(ValueError, "does not bind one supplementary receipt row"):
                    evaluate(self.census, BytesIO(self.receipt), [("publication", report)])

    def test_detached_projection_receipt_requires_exact_bytes(self):
        rows = (json_text(self.observation) + "\n").encode()
        report = json_bytes({**self.bound, "publication_receipt_sha256": sha256(rows).hexdigest()})
        result = evaluate(self.census, BytesIO(self.receipt), [("publication", report)], [("rows", rows)])
        self.assertEqual(result["publication_compared"], 1)
        with self.assertRaisesRegex(ValueError, "projection receipt could not be verified"):
            evaluate(self.census, BytesIO(self.receipt), [("publication", report)], [("rows", rows + b"\n")])

    def test_context_reviews_do_not_count_as_publications_and_must_be_disjoint(self):
        report = json_bytes({**self.bound, "projections": [self.observation]})
        result = evaluate(self.census, BytesIO(self.receipt), [], context_reviews=[("context", report)])
        self.assertEqual(result["publication_compared"], 0)
        self.assertEqual(result["publication_pending"], 1)
        self.assertEqual(result["context_reviewed"], 1)
        self.assertEqual(result["without_publication_or_context_review"], 0)
        with self.assertRaisesRegex(ValueError, "does not bind one supplementary receipt row"):
            evaluate(self.census, BytesIO(self.receipt), [("publication", report)],
                     context_reviews=[("context", report)])


if __name__ == "__main__":
    unittest.main()
