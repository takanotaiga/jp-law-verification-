from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from jplaw.counted_supplement_unnumbered_nuclear import NAMESPACE, evaluate, generate
from jplaw.prove import check
from jplaw.source import digest, json_bytes


BASELINE = Path("evidence/counted-supplement.json")
ROWS = Path("data/counted-supplement.jsonl")
REPORT = Path("evidence/counted-supplement-unnumbered-nuclear.json")
PROOF = Path("evidence/cases/CountedSupplementUnnumberedNuclear.lean")
MANIFEST = Path("evidence/counted-supplement-unnumbered-nuclear-certificates.json")


class CountedSupplementUnnumberedNuclearTest(unittest.TestCase):
    def setUp(self):
        self.raw = REPORT.read_bytes()
        self.report = json.loads(self.raw)

    def test_complete_host_cohort_resolves_an_unnumbered_shortage(self):
        summary = self.report["unnumbered_summary"]
        self.assertEqual((summary["references"], summary["revisions"], summary["host_laws"]), (3566, 717, 349))
        self.assertEqual(summary["extract_marking"], {"true": 2589, "unmarked": 974, "false": 3})
        self.assertEqual(summary["visible_xml"], {"address-range-resolved": 3317,
                                                  "counted-relative-insufficient-siblings": 3,
                                                  "counted-relative-source-unresolved": 246})
        self.assertEqual(sum(row["references"] for row in summary["largest_host_cohorts"][:3]), 2252)
        self.assertEqual(self.report["supplement_report_sha256"], digest(BASELINE))
        self.assertEqual(self.report["supplement_receipt_sha256"], json.loads(BASELINE.read_bytes())["output_receipt_sha256"])
        self.assertEqual(self.report["publication"]["articles"][-1]["anchor"], "DA00393")
        self.assertEqual(self.report["publication"]["original_target_articles"], [2, 3, 4, 5, 6])
        projections = self.report["projections"]
        self.assertEqual({row["edition_label_date"] for row in projections}, {"2025-06-06", "2117-12-31"})
        self.assertEqual(len(projections), 2)
        for row in projections:
            self.assertEqual([article["number"] for article in row["displayed_articles"]], [1, 3, 6, 7])
            self.assertEqual(row["omitted_original_target_articles"], [2, 4, 5])
            self.assertEqual(row["raw_supplement"]["extract"], "true")
            self.assertIsNone(row["raw_supplement"]["amend_law_num"])
            self.assertEqual(row["legal_applicability"], "unverified")

    def test_kernel_rejects_a_present_article_marked_absent(self):
        report_hash = sha256(self.raw).hexdigest()
        lean, bindings = generate(self.report, report_hash)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(lean, PROOF.read_bytes())
        self.assertEqual(bindings, manifest["bindings"])
        self.assertEqual(manifest["report_sha256"], report_hash)
        self.assertEqual(manifest["lean_sha256"], sha256(lean).hexdigest())
        self.assertEqual(manifest["lean_toolchain_sha256"], digest(Path("lean-toolchain")))
        self.assertEqual(len(bindings), 2)
        valid, diagnostic = check(PROOF, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, diagnostic)
        mutation = deepcopy(self.report)
        mutation["projections"][0]["omitted_original_target_articles"] = [2, 3, 4, 5]
        false_lean, false_bindings = generate(mutation, sha256(json_bytes(mutation)).hexdigest())
        with TemporaryDirectory() as directory:
            source = Path(directory) / "FalseOmission.lean"
            source.write_bytes(false_lean)
            valid, diagnostic = check(source, false_bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertFalse(valid, diagnostic)
        self.assertIn("rfl", diagnostic)

    @unittest.skipUnless(os.environ.get("JPLAW_PUBLICATION_INTEGRATION") == "1", "requires House and raw XML source caches")
    def test_replays_the_published_scope_and_both_raw_excerpts(self):
        with (sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db, ROWS.open("rb") as receipt):
            replayed = evaluate(Path("data"), db, BASELINE.read_bytes(), receipt, offline=True)
        self.assertEqual(json_bytes(replayed), self.raw)


if __name__ == "__main__":
    unittest.main()
