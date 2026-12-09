from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from jplaw.counted_supplement_article_publication import (
    AGREEMENT, DIFFERENCE, NAMESPACE, OMISSION, citation_binding, evaluate, generate,
)
from jplaw.prove import check
from jplaw.source import digest, json_bytes


COHORTS = Path("evidence/counted-supplement-article-publication-cohorts.json")
SUPPLEMENT = Path("evidence/counted-supplement.json")
ROWS = Path("data/counted-supplement.jsonl")
REPORT = Path("evidence/counted-supplement-article-publication.json")
LEAN = Path("evidence/cases/CountedSupplementArticlePublications.lean")
MANIFEST = Path("evidence/counted-supplement-article-publication-certificates.json")
PRIOR_COHORTS = {"平成11年法律第104号", "平成14年法律第152号", "令和5年法律第47号", "令和8年法律第46号"}
PRIOR_RECEIPT = "6f3df85a5c946d4a5874342cd2dd809df4fca031daee59816859594134b7d818"


class CountedSupplementArticlePublicationTest(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_whole_cohorts_distinguish_wrong_windows_and_agreements(self):
        cohorts = self.report["cohorts"]
        expected = {
            "平成11年法律第220号": {OMISSION: 60},
            "平成11年法律第104号": {OMISSION: 118, DIFFERENCE: 3},
            "平成14年法律第152号": {OMISSION: 142, DIFFERENCE: 26},
            "平成15年法律第61号": {OMISSION: 50, DIFFERENCE: 3, AGREEMENT: 1},
            "令和5年法律第47号": {OMISSION: 132, AGREEMENT: 14},
            "令和8年法律第46号": {OMISSION: 157, DIFFERENCE: 52, AGREEMENT: 1},
        }
        self.assertEqual({name: cohorts[name]["outcomes"] for name in expected}, expected)
        self.assertEqual(len(cohorts), 23)
        totals = {status: sum(cohort["outcomes"].get(status, 0) for cohort in cohorts.values())
                  for status in (OMISSION, DIFFERENCE, AGREEMENT)}
        self.assertEqual(totals, {OMISSION: 996, DIFFERENCE: 114, AGREEMENT: 69})
        self.assertEqual(sum(totals.values()), self.report["references"])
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

    def test_two_formulas_in_the_same_original_supplement_keep_different_targets(self):
        for law, finals in {
            "昭和36年法律第74号": [("前三条", 49, 26, 46, 48), ("前五十四条", 55, 26, 1, 54)],
            "昭和39年法律第29号": [("前三条", 21, 26, 18, 20), ("前二十三条", 24, 26, 1, 23)],
        }.items():
            with self.subTest(law=law):
                cohort = self.report["cohorts"][law]
                for formula, source, count, first, last in finals:
                    binding = citation_binding(cohort["publication"], formula)
                    self.assertEqual(binding["source_article"], source)
                    expected = [row["article"] for row in binding["original_preceding_targets"]]
                    self.assertEqual(expected, list(range(first, last + 1)))
                    self.assertEqual(sum(row["references"] for row in cohort["layouts"] if row["relative"] == formula), count)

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
        raw = receipt.getvalue()
        self.assertEqual(sha256(raw).hexdigest(), observed["publication_receipt_sha256"])
        lines = raw.splitlines(keepends=True)
        self.assertEqual(len(lines), observed["references"])
        prior = [line for line in lines if json.loads(line)["amendment"] in PRIOR_COHORTS]
        self.assertEqual(len(prior), 645)
        self.assertEqual(sha256(b"".join(prior)).hexdigest(), PRIOR_RECEIPT)
