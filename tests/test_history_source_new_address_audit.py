import json
import os
from pathlib import Path
import sqlite3
import unittest

from jplaw.history_source_new_address_audit import (
    FARM, SCHOOL, STATUS_COUNTS, TRANSITION_PATH, check_replacement, check_saving, run,
)
from jplaw.source import json_bytes


ARTIFACT = Path("evidence/history-source-new-address-adjudication.json")
BASELINE = Path("data/history-source-new-revisions-crossrefs.json")


class HistoricalNewAddressTests(unittest.TestCase):
    def setUp(self):
        self.result = json.loads(ARTIFACT.read_bytes())

    def test_all_candidates_grouped_and_no_case_declared_applicable(self):
        self.assertEqual(self.result["counts"]["dispositions"], STATUS_COUNTS)
        self.assertEqual(len(self.result["pairs"]), 15)
        self.assertEqual(sum(row["absent_pairs"] for row in self.result["by_host_target"]), 18)
        self.assertEqual({row["legal_applicability"] for row in self.result["pairs"]}, {"unverified"})

    def test_replacement_rejects_wrong_address_or_extra_wording(self):
        for law, pub, anchor, changed, wrong in (
            (FARM, "tax-farm-replacement", "CA00040", "第百三十一条第一項", "第百三十一条第二項"),
            (SCHOOL, "tax-school-replacement", "CA00179", "第百五十二条第五項", "第百五十二条第四項"),
        ):
            report, = [row for row in self.result["pairs"]
                       if row["selected_target"]["revision"].startswith(law)][:1]
            observed = report["selected_source_address"]["direct_sentences"][0]["text"]
            published = self.result["published_amendments"][pub]["anchors"][anchor]
            check_replacement(law, report["source_text"], observed, published)
            self.assertIn(changed, observed)
            with self.assertRaisesRegex(ValueError, "differs outside"):
                check_replacement(law, report["source_text"], observed.replace(changed, wrong), published)
            with self.assertRaisesRegex(ValueError, "does not apply exactly once"):
                check_replacement(law, report["source_text"], observed, published.replace(changed, wrong))

    def test_copayment_saving_rejects_postcommencement_rewrite(self):
        current = self.result["current_legacy_claim_waiver_path"]
        self.assertEqual(current["order"]["legacy_item"]["address"], ["34", "1", "4"])
        self.assertEqual(current["delegating_act"]["waiver_provision"]["address"], ["33", "3", ""])
        legacy = self.result["historic_copayment_path"]["2018-04-01"]
        base = legacy["deleted_range"]["path"]
        records = {base: ("Article", "18:25", 0, 0, 0)}
        texts = {base + "/Paragraph[1]/ParagraphSentence[1]/Sentence[1]": legacy["deleted_range"]["text"],
                 TRANSITION_PATH: legacy["saved_collection"]["text"]}
        row = next(r for r in self.result["pairs"] if r["status"] == "deleted-target-with-express-historic-saving")
        witness, = row["selected_source_address"]["direct_sentences"]
        self.assertEqual(check_saving((records, texts), witness["text"]), legacy)
        texts[TRANSITION_PATH] = texts[TRANSITION_PATH].replace("施行前", "施行後")
        with self.assertRaisesRegex(ValueError, "transitional saving"):
            check_saving((records, texts), witness["text"])

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires historical XML and the complete scan")
    def test_exact_replay(self):
        with sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db:
            value = run(Path("data"), db, BASELINE.read_bytes(), offline=True)
        self.assertEqual(ARTIFACT.read_bytes(), json_bytes(value))
