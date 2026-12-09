import json
import os
from pathlib import Path
import unittest

from jplaw.currency_rule_scan import rounding_cue, run, wording_cues
from jplaw.source import json_bytes


REPORT = Path("evidence/currency-rule-census.json")


class CurrencyRuleScanTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_required_and_permitted_rounding_are_separate(self):
        clauses = self.report["candidates"]
        ship = next(row for row in clauses if row["law"] == "132M10001000024" and row["address"] == ["50_2", "2"])
        salary = next(row for row in clauses if row["law"] == "327AC0000000093" and row["address"] == ["36", "1"])
        averaging = next(row for row in clauses if row["law"] == "424M60000800061" and row["address"] == ["3", "1"])
        self.assertEqual(rounding_cue(ship["text"]), "required-fee-truncation")
        self.assertEqual(rounding_cue(salary["text"]), "permitted-salary-truncation")
        self.assertEqual(rounding_cue(averaging["text"]), "nearest-yen-rounding-of-rate-average")
        self.assertEqual(rounding_cue(salary["text"].replace("できる。", "できない。")), "unclassified")
        self.assertEqual(rounding_cue(ship["text"].replace("切捨テテ", "切上ゲテ")), "unclassified")

    def test_reviewed_result_preserves_context_and_revision_signals(self):
        rows = self.report["candidates"]
        self.assertEqual(len(rows), 45)
        self.assertEqual(len(self.report["source_revisions"]), 25)
        self.assertEqual(self.report["active_unquoted_sentences"], 7687721)
        self.assertEqual(self.report["rounding_counts"],
                         {"unclassified": 38, "required-fee-truncation": 4, "permitted-salary-truncation": 2,
                          "nearest-yen-rounding-of-rate-average": 1})
        for row in rows:
            self.assertEqual(wording_cues(row["text"]), row["wording_cues"])
            self.assertIn(row["revision"], self.report["source_revisions"])
        splits = [row for row in rows if row["rounding_cue"] == "required-fee-truncation" and row["paragraph_context"]]
        self.assertEqual(len(splits), 2)
        self.assertTrue(all("手数料" in row["paragraph_context"][0]["text"] for row in splits))

    @unittest.skipUnless(os.environ.get("JPLAW_CORPUS_INTEGRATION") == "1", "requires the complete official corpus index")
    def test_full_corpus_scan_and_independent_source_audit(self):
        self.assertEqual(json_bytes(run(Path("data"), Path("data/law.db"))), REPORT.read_bytes())


if __name__ == "__main__":
    unittest.main()
