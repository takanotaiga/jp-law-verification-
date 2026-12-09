import json
import os
from pathlib import Path
import sqlite3
import unittest

from jplaw.architect_grade_citation_boundary import run as grade_run
from jplaw.history_national_second_spread_inventory import run as inventory_run, source_context
from jplaw.source import json_bytes


DATA = Path("data")
BASELINE = DATA / "history-national-second-spread-crossrefs.json"
INVENTORY = Path("evidence/history-national-second-spread-scope-inventory.json")
GRADE = Path("evidence/architect-grade-citation-boundary.json")


class NationalSecondSpreadInventoryTests(unittest.TestCase):
    def test_architect_grade_positives_and_controls(self):
        report = json.loads(GRADE.read_bytes())
        current = report["current"]
        self.assertEqual(current["screened_sentences"], 2_184_745)
        self.assertEqual(current["counts_by_following_token"], {"級": 2, "部": 20, "歳": 2, "分の": 1})
        self.assertEqual(current["target"]["wrong_article_paths"], [])
        hits = [r for r in current["observations"] if r["status"] == "confirmed-architect-grade-token-boundary"]
        self.assertEqual({r["existing_parse"]["article"] for r in hits}, {"8_2_1", "8_2_2"})
        self.assertEqual({r["bounded_proposal"]["article"] for r in hits}, {"8_2"})
        for row in hits:
            start, end = row["bounded_proposal"]["span"]
            self.assertEqual(row["source_text"][start:end], "建築士法第八条の二")
        self.assertEqual(report["historical_case"]["witness"]["corrected_address"], ["12", "", ""])
        authentic = current["authenticated_controls"]
        self.assertEqual([row["unchanged_parse"]["article"] for row in authentic], ["5_2", "5_2", "8_2", "8_2"])
        self.assertIn("（第一号に限る。）の一級建築士", authentic[-1]["source_text"])

    def test_missing_paths_and_official_date_floor_remain_separate(self):
        report = json.loads(INVENTORY.read_bytes())
        self.assertEqual((report["reviewed_pairs"], report["source_occurrences"], report["patterns"]), (37, 30, 29))
        self.assertEqual(report["official_date_queries"], 27)
        self.assertEqual(report["dispositions"]["literal-address-absent-in-date-selected-target"], 12)
        for row in report["observations"]:
            source = row["source_reference"]
            start, stop = source["span"]
            self.assertEqual(source["source_text"][start:stop], source["quote"])
            self.assertEqual(row["legal_applicability"], "unverified")
            if row["official_date_comparison"] is None:
                self.assertLess(row["asof"], row["api_asof_floor"])

    def test_source_span_mutation_is_rejected(self):
        row = {"path": "source", "span": (0, len("第十二条の一")), "quote": "第十二条の一"}
        mutated = "第十三条の一級建築士試験"
        with self.assertRaisesRegex(ValueError, "recreate the complete observed citation"):
            source_context(({}, {"source": mutated}), row)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires pinned current and historical XML")
    def test_both_independent_replays(self):
        baseline = BASELINE.read_bytes()
        with sqlite3.connect((DATA / "law.db").resolve().as_uri() + "?mode=ro", uri=True) as db:
            self.assertEqual(INVENTORY.read_bytes(), json_bytes(inventory_run(DATA, db, baseline, offline=True)))
            self.assertEqual(GRADE.read_bytes(), json_bytes(grade_run(DATA, db, baseline, offline=True)))
