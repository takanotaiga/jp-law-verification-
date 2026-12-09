from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.postal_life_insurance_repeal import NAMESPACE, evaluate, generate
from jplaw.prove import check
from jplaw.source import digest, json_bytes


CONTEXT = Path("evidence/history-source-context-audit.json")
REPORT = Path("evidence/postal-life-insurance-repeal.json")
PROOF = Path("evidence/cases/PostalLifeInsuranceRepeal.lean")
MANIFEST = Path("evidence/postal-life-insurance-repeal-certificates.json")


class PostalLifeInsuranceRepealTest(unittest.TestCase):
    def setUp(self):
        self.raw = REPORT.read_bytes()
        self.report = json.loads(self.raw)

    def test_published_renumbering_repeal_and_saved_scope_are_separate(self):
        trace = self.report["reconstructed_article_3"]
        self.assertEqual(trace["original_article_3"][0], ["CB00008", "（代表機関）"])
        self.assertEqual([(r["article"], r["effective"]) for r in trace["stages"]],
                         [("2_2", "1951-04-01"), ("3", "1991-04-01"), ("3", "2003-04-01")])
        self.assertEqual(self.report["citation"]["printed_address"], ["34", "7", "1", "2"])
        self.assertEqual(self.report["citation"]["reference"]["temporal_qualifier"]["quote"], "廃止前の簡易生命保険法（")
        self.assertEqual(self.report["transition"]["repeal_day"], "2007-10-01")
        self.assertIn(3, self.report["transition"]["excluded_articles"])
        self.assertIn("この法律の施行前に効力が生じた", self.report["transition"]["renamed_saving"])
        self.assertEqual(self.report["transition"]["separate_successor_guarantee"][-1][0], "CA00092")
        self.assertEqual(self.report["transition"]["later_retained_amendment"][-1][0], "CA00608")
        self.assertEqual(self.report["source_context_sha256"], digest(CONTEXT))
        editions = self.report["target_editions"]
        self.assertEqual([(e["date"], e["remain_in_force"]) for e in editions],
                         [("2007-10-01", False), ("2017-06-02", True), ("2018-08-20", True),
                          ("2019-04-01", True), ("2020-04-01", True)])
        for edition in editions:
            self.assertEqual(edition["caption"], "（政府保証）")
            self.assertEqual(edition["body"], trace["body"])
            self.assertEqual(edition["repeal_status"], "Repeal")
            self.assertEqual(edition["legal_applicability"], "unverified")

    def test_lean_rejects_falsified_article3_preservation_and_text(self):
        source, bindings = generate(self.report, sha256(self.raw).hexdigest())
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(PROOF.read_bytes(), source)
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(manifest["report_sha256"], digest(REPORT))
        self.assertEqual(manifest["lean_sha256"], digest(PROOF))
        valid, diagnostic = check(PROOF, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, diagnostic)

        preservation, xml = deepcopy(self.report), deepcopy(self.report)
        preservation["transition"]["excluded_articles"].remove(3)
        xml["target_editions"][-1]["body"] = xml["reconstructed_article_3"]["original_article_3"][1][1]
        with TemporaryDirectory() as directory:
            candidate = Path(directory) / "FalsePostalInsurance.lean"
            for mutation in (preservation, xml):
                code, affected = generate(mutation, sha256(json_bytes(mutation)).hexdigest())
                candidate.write_bytes(code)
                accepted, diagnostic = check(candidate, affected, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(accepted, diagnostic)
                self.assertIn("rfl", diagnostic)

    @unittest.skipUnless(os.environ.get("JPLAW_PUBLICATION_INTEGRATION") == "1", "requires pinned authoritative caches")
    def test_replays_the_original_gazette_publications_and_all_five_xml_editions(self):
        report = evaluate(Path("data"), CONTEXT.read_bytes(), offline=True)
        self.assertEqual(json_bytes(report), self.raw)


if __name__ == "__main__":
    unittest.main()
