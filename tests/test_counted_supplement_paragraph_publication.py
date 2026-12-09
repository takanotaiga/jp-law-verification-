from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from jplaw.counted_supplement_paragraph_publication import DIFFERENCE, NAMESPACE, OMISSION, evaluate, generate
from jplaw.prove import check
from jplaw.source import digest, json_bytes


COHORTS = Path("evidence/counted-supplement-paragraph-publication-cohorts.json")
SUPPLEMENT = Path("evidence/counted-supplement.json")
ROWS = Path("data/counted-supplement.jsonl")
REPORT = Path("evidence/counted-supplement-paragraph-publication.json")
LEAN = Path("evidence/cases/CountedSupplementParagraphPublications.lean")
MANIFEST = Path("evidence/counted-supplement-paragraph-publication-certificates.json")


class CountedSupplementParagraphPublicationTest(unittest.TestCase):
    def setUp(self):
        self.raw = REPORT.read_bytes()
        self.report = json.loads(self.raw)

    def test_complete_cohorts_distinguish_missing_and_shifted_windows(self):
        cohorts = self.report["cohorts"]
        observed = {name: (row["hosts"], row["outcomes"]) for name, row in cohorts.items()}
        self.assertEqual(observed, {"平成16年法律第146号": (2, {OMISSION: 1, DIFFERENCE: 3}),
                                    "昭和39年法律第169号": (8, {OMISSION: 68}),
                                    "昭和51年法律第54号": (2, {OMISSION: 1, DIFFERENCE: 10})})
        self.assertEqual(self.report["references"], 83)
        self.assertEqual(self.report["cohorts_sha256"], digest(COHORTS))
        self.assertEqual(self.report["supplement_report_sha256"], digest(SUPPLEMENT))
        self.assertEqual(self.report["supplement_receipt_sha256"], json.loads(SUPPLEMENT.read_bytes())["output_receipt_sha256"])
        special = cohorts["平成16年法律第146号"]["examples"][DIFFERENCE]
        pension = cohorts["昭和51年法律第54号"]["examples"][DIFFERENCE]
        self.assertEqual(special["visible_window_numbers"], [1, 2, 3])
        self.assertEqual(special["original_target_paragraphs"], [2, 3, 4])
        self.assertEqual(special["omitted_original_target_paragraphs"], [4])
        self.assertEqual(pension["visible_window_numbers"], [3, 4, 5])
        self.assertEqual(pension["original_target_paragraphs"], [4, 5, 6])
        self.assertEqual(pension["omitted_original_target_paragraphs"], [6])
        for row in (special, pension):
            self.assertEqual(row["visible_window_observation"], "address-range-resolved")
            self.assertEqual(row["legal_applicability"], "unverified")
        original = cohorts["昭和39年法律第169号"]["publication"]
        self.assertEqual([row["anchor"] for row in original["original_preceding_targets"]],
                         ["DA00166", "DA00168", "DA00170"])

    def test_kernel_rejects_incorrect_targets_removals_and_dispositions(self):
        lean, bindings = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(lean, LEAN.read_bytes())
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(manifest["report_sha256"], sha256(self.raw).hexdigest())
        self.assertEqual(manifest["lean_sha256"], sha256(lean).hexdigest())
        self.assertEqual(manifest["lean_toolchain_sha256"], digest(Path("lean-toolchain")))
        valid, diagnostic = check(LEAN, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, diagnostic)

        wrong_window, wrong_omissions, wrong_grade = (deepcopy(self.report) for _ in range(3))
        wrong_window["cohorts"]["昭和39年法律第169号"]["publication"]["original_preceding_targets"][0]["number"] = 1
        wrong_omissions["cohorts"]["昭和51年法律第54号"]["layouts"][0]["omissions"] = [5]
        shape, = [row for row in wrong_grade["cohorts"]["平成16年法律第146号"]["layouts"]
                  if row["comparison"] == DIFFERENCE]
        shape["comparison"] = OMISSION
        with TemporaryDirectory() as directory:
            path = Path(directory) / "IncorrectProjection.lean"
            for mutation in (wrong_window, wrong_omissions, wrong_grade):
                mutated_lean, mutated_bindings = generate(mutation)
                path.write_bytes(mutated_lean)
                valid, diagnostic = check(path, mutated_bindings, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid, diagnostic)
                self.assertIn("rfl", diagnostic)

    @unittest.skipUnless(os.environ.get("JPLAW_PUBLICATION_INTEGRATION") == "1", "requires pinned publication and XML caches")
    def test_replays_house_transcriptions_and_all_raw_projections(self):
        outgoing = BytesIO()
        with (sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db, ROWS.open("rb") as incoming):
            report = evaluate(Path("data"), db, COHORTS.read_bytes(), SUPPLEMENT.read_bytes(), incoming,
                              outgoing, offline=True)
        self.assertEqual(json_bytes(report), self.raw)
        self.assertEqual(sha256(outgoing.getvalue()).hexdigest(), report["publication_receipt_sha256"])
        self.assertEqual(len(outgoing.getvalue().splitlines()), report["references"])


if __name__ == "__main__":
    unittest.main()
