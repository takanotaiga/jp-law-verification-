import json
import os
from pathlib import Path
import unittest

from jplaw.source import json_bytes
from jplaw.sprinkler_publication import publication, run as replay_publication
from jplaw.temperature_schedule_census import classify, run as replay_census


CENSUS = Path("evidence/temperature-schedule-census.json")
PUBLICATION = Path("evidence/sprinkler-publication.json")


class TemperatureScheduleCensusTests(unittest.TestCase):
    def test_fractional_gaps_and_inclusive_overlap_are_distinct(self):
        def cells(second_upper, last_lower):
            return {1: {1: [{"text": "標示温度の区分", "path": "/h"}]},
                    2: {1: [{"text": second_upper, "path": "/a"}]},
                    3: {1: [{"text": last_lower, "path": "/b"}]}}
        gap = classify(cells("五十七度以上七十八度以下", "七十九度以上"), 1)
        self.assertEqual(gap["gap_candidates"], [{"left": "/a", "right": "/b", "twice_midpoint": 157,
                                                  "has_unassigned_integer": False}])
        self.assertEqual(classify(cells("七十九度未満", "七十九度以上"), 1)["gap_candidates"], [])
        self.assertEqual(classify(cells("七十九度未満", "七十九度以上"), 1, complex_layout=True)["status"],
                         "nonrectangular-or-multiple-sentences")
        self.assertEqual(len(classify(cells("七十九度以下", "七十九度以上"), 1)["overlap_candidates"]), 1)
        unsupported = cells("五十七度以上七十八度以下", "七十九度以上")
        unsupported[2][1].append({"text": "又は重層住宅に設けること。", "path": "/text"})
        self.assertEqual(classify(unsupported, 1)["status"], "nonrectangular-or-multiple-sentences")

    def test_publication_rejects_a_changed_printed_endpoint(self):
        source = json.loads(PUBLICATION.read_bytes())
        record = source["publications"]["promulgation"]
        rows = record["rows"]
        table = "標示温度の区分 試験温度\n" + "\n".join("  ".join(r) for r in rows) + "\n二 前号の試験後"
        pages = ["第五条の二 ワックスによるコーティングを施したヘッド（第一号において「ワックスヘッ ［新設］",
                 table, record["marking_summary"]]
        self.assertEqual(publication(pages, 1, 2, 3, rows)["new_article"], "5_2")
        pages[1] = pages[1].replace("七十八度以下", "七十九度未満")
        with self.assertRaisesRegex(ValueError, "rows differ"):
            publication(pages, 1, 2, 3, rows)

    def test_census_links_wax_boundaries_to_printed_article(self):
        result = json.loads(CENSUS.read_bytes())
        rows = [row for row in result["columns"] if row.get("gap_candidates")]
        self.assertEqual(result["revisions_screened"], 10_955)
        wax, = [row for row in rows if row.get("containing_article_number") == "5_2"]
        self.assertEqual([r["twice_midpoint"] for r in wax["gap_candidates"]], [157, 241, 325, 407, 519])
        self.assertIn(wax["revision"], result["source_revisions"])

    @unittest.skipUnless(os.environ.get("JPLAW_CORPUS_INTEGRATION") == "1", "requires the pinned corpus")
    def test_repeat_census(self):
        self.assertEqual(CENSUS.read_bytes(), json_bytes(replay_census(Path("data"), Path("data/law.db"))))

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires official PDF and XML sources")
    def test_repeat_primary_edition_and_publication_review(self):
        self.assertEqual(PUBLICATION.read_bytes(), json_bytes(replay_publication(Path("data"), offline=True)))
