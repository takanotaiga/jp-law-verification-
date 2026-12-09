from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import unittest

from jplaw.source import json_bytes
from jplaw.supplement_salary_amendment_replay import commencement_114, evaluate, instruction, supplementary_exceptions


REPORT = Path("evidence/supplement-salary-amendment-replay.json")
PREFIX = "counted-supplement-paragraph-publication"
CONFIG = Path(f"evidence/{PREFIX}-cohorts.json")
PARENT = Path(f"evidence/{PREFIX}.json")
ROWS = Path(f"data/{PREFIX}.jsonl")


class SupplementSalaryAmendmentReplayTest(unittest.TestCase):
    def setUp(self):
        self.raw = REPORT.read_bytes()
        self.report = json.loads(self.raw)

    def test_separate_commencement_scopes_and_exact_residual_text(self):
        expected = [(5, "main", "2005-12-01", [2, 3]), (6, "main", "2006-04-01", [2, 3]),
                    (11, "supplement", "2006-04-01", [4]), (12, "supplement", "2013-01-01", [4])]
        stages = self.report["stages"]
        self.assertEqual([(s["article"], s["scope"], s["commencement_date"], s["target_paragraphs"]) for s in stages],
                         expected)
        self.assertEqual([[m[0] for m in s["published_block"]] for s in stages],
                         [["CA00028", "CA00029", "CA00030"], ["CA00031", "CA00032", "CA00033"],
                          ["DA00140", "DA00141"], ["DA00535", "DA00536"]])
        self.assertEqual(self.report["parent_report_sha256"], sha256(PARENT.read_bytes()).hexdigest())
        self.assertEqual(self.report["matches_replay"], 6)
        observations = self.report["observations"]
        self.assertEqual(len(observations), 7)
        self.assertEqual({o["number"] for o in observations if o["matches_replay"]}, {2, 3})
        self.assertTrue(any(o["edition_label_date"] == "2117-12-31" for o in observations))
        residual, = [o for o in observations if not o["matches_replay"]]
        self.assertEqual(residual["number"], 4)
        self.assertEqual(residual["edition_label_date"], "2025-10-01")
        self.assertEqual([(op["replayed_text"], op["xml_text"]) for op in residual["remaining_edits"]],
                         [("三", "五"), ("三", "四")])
        paragraph_4 = next(p["text"] for p in self.report["replayed_paragraphs"] if p["number"] == 4)
        self.assertIn("第六条の四第四項第三号", paragraph_4)
        self.assertIn("同法第二条の三", paragraph_4)
        self.assertIn("第六条の四第四項第五号", residual["xml_direct_prose"])
        self.assertIn("同法第二条の四", residual["xml_direct_prose"])
        self.assertEqual(residual["legal_applicability"], "unverified")

    def test_amendment_and_date_parsers_keep_main_and_supplementary_scopes_separate(self):
        first = self.report["stages"][0]["published_commencement"][0][1]
        self.assertEqual(commencement_114(first, date(2005, 11, 1))[5], "2005-11-01")
        self.assertEqual(commencement_114(first, date(2005, 12, 7))[5], "2006-01-01")
        with self.assertRaisesRegex(ValueError, "commencement provision"):
            commencement_114(first.replace("第二条、第四条及び第六条", "第二条及び第四条"), date(2005, 11, 7))
        with self.assertRaisesRegex(ValueError, "amendment instruction"):
            instruction("附則第四項後段中「第三号」を「第五号」に改める。")
        scopes = [["statement", "一　附則第十一条から第十三条までの規定　公布の日"],
                  ["statement", "二　第六条中先行法附則第七条の改正規定　公布の日"]]
        self.assertEqual(supplementary_exceptions(scopes), {11, 12, 13})

    @unittest.skipUnless(os.environ.get("JPLAW_PUBLICATION_INTEGRATION") == "1", "requires pinned House and raw XML sources")
    def test_reproduces_clause_dates_and_all_seven_text_comparisons_from_official_sources(self):
        with (sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db, ROWS.open("rb") as receipt):
            replayed = evaluate(Path("data"), db, CONFIG.read_bytes(), PARENT.read_bytes(), receipt, offline=True)
        self.assertEqual(json_bytes(replayed), self.raw)


if __name__ == "__main__":
    unittest.main()
