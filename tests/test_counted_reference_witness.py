from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from jplaw.counted_reference_witness import NAMESPACE, generate, project, quoted_before
from jplaw.prove import check
from jplaw.source import json_bytes


REPORT = Path("evidence/counted-reference-witnesses.json")
PROOF = Path("evidence/cases/CountedReferenceWitnessCertificates.lean")
MANIFEST = Path("evidence/counted-reference-witness-certificates.json")
BASELINE = Path("evidence/metrics.json")


class CountedReferenceWitnessTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_local_candidate_counts_preserve_other_contexts(self):
        counts = self.report["screen"]["counts"]
        self.assertEqual(sum(counts.values()), 13481)
        self.assertEqual(counts["ordinary-local-candidate"], 2)
        self.assertEqual(counts["inline-quotation-requires-reading-context"], 431)
        self.assertEqual(counts["table-or-other-layout-requires-context"], 239)
        self.assertEqual([len(row["preceding_local_paragraphs"]) for row in self.report["observations"]], [1, 0])
        for row in self.report["observations"]:
            self.assertEqual(row["citation"]["required_predecessors"], 2)
            self.assertEqual(row["legal_applicability"], "unverified")

    def test_inline_reading_substitution_is_kept_outside_ordinary_scope(self):
        text = "同項中「嫌疑を含む『前二項』」とあるのは、前二項とする。"
        inner, outer = text.index("前二項"), text.rindex("前二項")
        self.assertTrue(quoted_before(text, inner))
        self.assertFalse(quoted_before(text, outer))

    def test_three_certificates_recheck_and_reject_wrong_required_count(self):
        lean, bindings = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(len(bindings), 3)
        self.assertEqual(lean, PROOF.read_bytes())
        self.assertEqual(bindings, manifest["bindings"])
        self.assertEqual(sha256(REPORT.read_bytes()).hexdigest(), manifest["report_sha256"])
        self.assertEqual(sha256(lean).hexdigest(), manifest["lean_sha256"])
        self.assertEqual(sha256(Path("lean-toolchain").read_bytes()).hexdigest(), manifest["lean_toolchain_sha256"])
        valid, log = check(PROOF, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, log)
        with TemporaryDirectory() as tmp:
            changed = Path(tmp) / "WrongCount.lean"
            revised = lean.replace(b".length < 2)", b".length < 1)", 1)
            self.assertNotEqual(lean, revised)
            changed.write_bytes(revised)
            valid, _ = check(changed, bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid)

    def test_amendment_moved_an_unchanged_reference_into_the_second_paragraph(self):
        replay = self.report["act_93_amendment_replay"]
        self.assertEqual(replay["amendment"]["removed_paragraphs"], [2, 5])
        self.assertEqual(replay["amendment"]["renumbered_paragraphs"], [[3, 2], [4, 3], [6, 4]])
        self.assertEqual(replay["original"]["body_of_paragraph_3"], replay["later_body_of_paragraph_2"])
        self.assertIn("前二項", replay["later_body_of_paragraph_2"])

    @unittest.skipUnless(os.environ.get("JPLAW_CORPUS_INTEGRATION") == "1", "requires full index and archived XML")
    def test_entire_lexical_screen_and_original_xml_replay(self):
        baseline = BASELINE.read_bytes()
        with sqlite3.connect("file:data/law.db?mode=ro", uri=True) as database:
            result = project(Path("data"), database, json.loads(baseline)["bulk_sha256"], offline=True)
        result["baseline_metrics_sha256"] = sha256(baseline).hexdigest()
        self.assertEqual(json_bytes(result), REPORT.read_bytes())


if __name__ == "__main__":
    unittest.main()
