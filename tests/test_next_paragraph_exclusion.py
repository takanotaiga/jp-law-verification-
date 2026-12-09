import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from jplaw.next_paragraph_exclusion import CUE, DUTY, BAN, NAMESPACE, generate, occurrence, run
from jplaw.prove import check
from jplaw.source import digest, json_bytes


REPORT = Path("evidence/next-paragraph-exclusion.json")
CERT = Path("evidence/cases/NextParagraphExclusionCertificates.lean")
MANIFEST = Path("evidence/next-paragraph-exclusion-certificates.json")
SCREEN = Path("evidence/same-article-opposition.json")


class NextParagraphExclusionTests(unittest.TestCase):
    def test_next_means_a_live_consecutive_printed_paragraph(self):
        article = "/Law[1]/LawBody[1]/MainProvision[1]/Article[3]"
        first = article + "/Paragraph[4]"
        second = article + "/Paragraph[5]"
        lead = first + "/ParagraphSentence[1]/Sentence[1]"
        target = second + "/ParagraphSentence[1]/Sentence[1]"
        nodes = {first: ("Paragraph", "4", 0, 0, 0), second: ("Paragraph", "5", 0, 0, 0),
                 lead: ("Sentence", "1", 0, 0, 0), target: ("Sentence", "1", 0, 0, 0)}
        reads = {lead: DUTY, target: BAN}
        found = CUE.search(DUTY)
        good = occurrence("edition", lead, DUTY, found, nodes, reads)
        self.assertEqual(good["status"], "opposing-marker-lead")
        for mutant in (("Paragraph", "6", 0, 0, 0), ("Paragraph", "5", 1, 0, 0)):
            with self.subTest(mutant=mutant):
                result = occurrence("edition", lead, DUTY, found, {**nodes, second: mutant}, reads)
                self.assertEqual(result["status"], "next-paragraph-order-unverified")
        quoted = "「" + found[0] + "」とある。"
        result = occurrence("edition", lead, quoted, CUE.search(quoted), nodes, {**reads, lead: quoted})
        self.assertEqual(result["status"], "inline-quotation-review")

    def test_original_sources_remain_narrowly_scoped(self):
        report = json.loads(REPORT.read_bytes())
        self.assertEqual(report["census"]["screened_sentences"], 2_184_745)
        self.assertEqual(len(report["census"]["occurrences"]), 125)
        self.assertEqual(report["census"]["status_counts"]["opposing-marker-lead"], 1)
        self.assertEqual(report["earlier_frame"]["cue"], "scope-and-priority-unreviewed")
        self.assertEqual(report["earlier_frame"]["sha256"], digest(SCREEN))
        source = report["land_improvement"]
        self.assertEqual(set(source["act"]["articles"]), {"7", "8"})
        self.assertEqual(set(source["cabinet_order"]["articles"]), {"2", "3"})
        self.assertEqual(set(source["ministry_regulation"]["articles"]), {"15"})
        self.assertEqual(source["compliant_special_project"]["next-paragraph-subject"]["duty"], False)
        self.assertEqual(source["compliant_special_project"]["next-paragraph-prohibition"]["duty"], True)

    def test_scope_certificates_fail_if_exception_is_removed(self):
        report = json.loads(REPORT.read_bytes())
        lean, bindings = generate(report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(CERT.read_bytes(), lean)
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(manifest["report_sha256"], digest(REPORT))
        valid, output = check(CERT, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "WrongScope.lean"
            token = b" && !(nextScope reading special criteria)"
            self.assertIn(token, lean)
            path.write_bytes(lean.replace(token, b""))
            valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid, output)
            self.assertIn("error:", output)

    @unittest.skipUnless(os.environ.get("JPLAW_CORPUS_INTEGRATION") == "1", "requires the complete indexed corpus")
    def test_full_raw_official_replay(self):
        with sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db:
            actual = run(Path("data"), db, SCREEN.read_bytes(), offline=True)
        self.assertEqual(REPORT.read_bytes(), json_bytes(actual))
