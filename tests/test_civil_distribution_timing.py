import copy
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from jplaw.civil_distribution_timing import NAMESPACE, generate, run, verify_publication
from jplaw.prove import check
from jplaw.source import digest, json_bytes


REPORT = Path("evidence/civil-distribution-timing.json")
CERT = Path("evidence/cases/CivilDistributionTimingCertificates.lean")
MANIFEST = Path("evidence/civil-distribution-timing-certificates.json")
SAMPLE = Path("evidence/opposition-probability-review.json")


class CivilDistributionTimingTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_reviewed_wait_is_a_narrow_subset_of_current_four_week_wording(self):
        census = self.report["current_phrase_census"]
        self.assertEqual(census["screened_current_main_sentences"], 1_100)
        self.assertEqual(len(census["four_week_wording"]), 7)
        self.assertEqual([r["article_number"] for r in census["four_week_wording"]
                          if r["has_exactly_stated_service_based_wait"]], ["159", "161", "166"])
        self.assertEqual(self.report["edition_dates"]["e_gov_edition_date"], "2020-04-01")
        self.assertEqual(len(self.report["family_support_types"]), 4)

    def test_source_replay_rejects_changed_time_or_mismatched_transition(self):
        editions = self.report["editions"]
        clauses = self.report["enacted_amendment"]["anchors"]
        self.assertEqual(verify_publication(editions, clauses), self.report["operative_text_chain"])
        mutated = copy.deepcopy(editions)
        paragraph = "Paragraph[5]/ParagraphSentence[1]/Sentence[1]"
        sentences = mutated["current"]["articles"]["161"]["sentence_rows"]
        sentences[paragraph] = sentences[paragraph].replace("四週間", "三週間")
        with self.assertRaisesRegex(ValueError, "House amendment and both effective editions disagree"):
            verify_publication(mutated, clauses)
        malformed = {**clauses, "DA00168": clauses["DA00168"].replace("施行日前に申し立てられた", "施行日前に供託された")}
        with self.assertRaisesRegex(ValueError, "same filing-date boundary"):
            verify_publication(editions, malformed)

    def test_axiom_free_certificates_reject_removed_gate_and_wrong_aggregation(self):
        code, bindings = generate(self.report)
        self.assertEqual(CERT.read_bytes(), code)
        self.assertEqual(json.loads(MANIFEST.read_bytes())["report_sha256"], digest(REPORT))
        valid, output = check(CERT, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "Changed.lean"
            for old, new in (("endOfWait ≤ orderedAt", "True"), ("supportClaims.any id", "supportClaims.all id")):
                self.assertIn(old.encode(), code)
                path.write_bytes(code.replace(old.encode(), new.encode()))
                accepted, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(accepted, output)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires three official editions and enacted text")
    def test_replay_original_case_chain(self):
        with sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db:
            report = run(Path("data"), db, SAMPLE.read_bytes(), offline=True)
        self.assertEqual(REPORT.read_bytes(), json_bytes(report))
