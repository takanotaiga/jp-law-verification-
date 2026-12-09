from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from jplaw.counted_supplement_article_publication import AGREEMENT, DIFFERENCE, NAMESPACE, OMISSION, evaluate, generate
from jplaw.prove import check
from jplaw.source import digest, json_bytes


COHORTS = Path("evidence/counted-supplement-article-publication-cohorts.json")
SUPPLEMENT = Path("evidence/counted-supplement.json")
ROWS = Path("data/counted-supplement.jsonl")
REPORT = Path("evidence/counted-supplement-article-publication.json")
LEAN = Path("evidence/cases/CountedSupplementArticlePublications.lean")
MANIFEST = Path("evidence/counted-supplement-article-publication-certificates.json")


class CountedSupplementArticlePublicationTest(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_whole_cohorts_distinguish_wrong_windows_and_agreements(self):
        cohorts = self.report["cohorts"]
        expected = {
            "平成11年法律第104号": {OMISSION: 118, DIFFERENCE: 3},
            "平成14年法律第152号": {OMISSION: 142, DIFFERENCE: 26},
            "令和5年法律第47号": {OMISSION: 132, AGREEMENT: 14},
            "令和8年法律第46号": {OMISSION: 157, DIFFERENCE: 52, AGREEMENT: 1},
        }
        self.assertEqual({name: row["outcomes"] for name, row in cohorts.items()}, expected)
        self.assertEqual(sum(sum(counts.values()) for counts in expected.values()), self.report["references"])
        self.assertEqual(self.report["cohorts_sha256"], digest(COHORTS))
        self.assertEqual(self.report["supplement_report_sha256"], digest(SUPPLEMENT))
        self.assertEqual(self.report["supplement_receipt_sha256"], json.loads(SUPPLEMENT.read_bytes())["output_receipt_sha256"])
        self.assertIn(["DA00230", "一　附則第五条の規定　公布の日"],
                      cohorts["令和8年法律第46号"]["publication"]["contiguous_publication"])
        witness = cohorts["平成14年法律第152号"]["examples"][DIFFERENCE]
        self.assertEqual(witness["visible_window_numbers"], [1, 2, 4])
        self.assertEqual(witness["original_target_articles"], [2, 3, 4])
        self.assertEqual(witness["omitted_original_target_articles"], [3])
        self.assertEqual(witness["reference"]["status"], "counted-relative-supplement-context")
        self.assertEqual(witness["legal_applicability"], "unverified")

    def test_lean_rejects_a_wrong_visible_window_label_and_wrong_publication_targets(self):
        source, bindings = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(LEAN.read_bytes(), source)
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(manifest["lean_sha256"], sha256(source).hexdigest())
        self.assertEqual(manifest["report_sha256"], digest(REPORT))
        valid, output = check(LEAN, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        mislabelled, bad_original = deepcopy(self.report), deepcopy(self.report)
        wrong = next(s for s in mislabelled["cohorts"]["平成14年法律第152号"]["layouts"] if s["comparison"] == DIFFERENCE)
        wrong["comparison"] = AGREEMENT
        bad_original["cohorts"]["令和8年法律第46号"]["publication"]["original_preceding_targets"][0]["article"] = 1
        with TemporaryDirectory() as work:
            target = Path(work) / "Mutation.lean"
            for mutation in (mislabelled, bad_original):
                changed, bad_bindings = generate(mutation)
                target.write_bytes(changed)
                valid, output = check(target, bad_bindings, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid, output)

    @unittest.skipUnless(os.environ.get("JPLAW_PUBLICATION_INTEGRATION") == "1", "requires the full pinned source caches")
    def test_raw_xml_and_all_original_publications_reproduce_the_receipt(self):
        receipt = BytesIO()
        with (sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db, ROWS.open("rb") as input_rows):
            observed = evaluate(Path("data"), db, COHORTS.read_bytes(), SUPPLEMENT.read_bytes(), input_rows,
                                receipt, offline=True)
        self.assertEqual(json_bytes(observed), REPORT.read_bytes())
        self.assertEqual(sha256(receipt.getvalue()).hexdigest(), observed["publication_receipt_sha256"])
        self.assertEqual(len(receipt.getvalue().splitlines()), observed["references"])
