import json
import os
from pathlib import Path
import unittest

from jplaw.history_ship_gazette_scope import EDIT, evaluate, pdf_text, published_scope, transcript
from jplaw.source import json_bytes


REPORT = Path("evidence/history-ship-gazette-scope.json")


class ShipGazetteScopeTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_report_keeps_the_original_phrase_outside_the_2014_scope(self):
        self.assertEqual(self.report["publication"]["directive"], "第五十五条中「第十六条」を「第五条第五号」に改める。")
        self.assertEqual(self.report["publication"]["effective"], "2014-07-01")
        self.assertEqual([page["page"] for page in self.report["issues"]["pages"]], [38, 39])
        dates = self.report["earlier_archive_search"]["earlier_dates"]
        self.assertEqual(len(dates), 14)
        self.assertIn("1998-03-31", {row["date"] for row in dates})
        self.assertEqual([row["date"] for row in dates if row["archive_observation"]["rows"]],
                         ["2005-03-28", "2008-10-29"])
        self.assertTrue(all("representative_frame" in row for row in dates if row["archive_observation"]["rows"]))
        self.assertIn("unverified", self.report["limits"][1])

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires verified Gazette files")
    def test_raw_source_reproduction_and_mutation(self):
        root = Path("data")
        self.assertEqual(json_bytes(evaluate(root, offline=True)), REPORT.read_bytes())
        first, second = (pdf_text(root / page["archive"]) for page in self.report["issues"]["pages"])
        # Preserve the extracted reading order but substitute or extend the
        # operative clause to ensure these alternatives do not verify.
        normalized = transcript(second)
        for amendment in (EDIT.replace("第五十五条", "第四十一条"), EDIT + "第四十一条を改める。"):
            with self.assertRaises(ValueError):
                published_scope(first, normalized.replace(EDIT, amendment))


if __name__ == "__main__":
    unittest.main()
