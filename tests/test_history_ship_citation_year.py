from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.history_ship_citation_year import NAMESPACE, evaluate, generate, mismatch
from jplaw.prove import check
from jplaw.source import json_bytes


REPORT = Path("evidence/history-ship-citation-year.json")
PROOF = Path("evidence/cases/ShipCitationYearCertificates.lean")
MANIFEST = Path("evidence/history-ship-citation-year-certificates.json")


class ShipCitationYearTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_one_persistent_finding_and_two_original_cohort_observations(self):
        self.assertEqual(self.report["finding_count"], 1)
        self.assertEqual(self.report["finding"]["changed_component"], "promulgation-year")
        self.assertEqual(self.report["finding"]["address"], ["1_2", "7", ""])
        sources = self.report["source_editions"]
        dates = [row["source"]["date"] for row in sources if row["cohort_citation"]]
        self.assertEqual(dates, ["2019-12-16", "2023-01-01"])
        self.assertEqual(len(sources), 4)
        self.assertEqual(sources[-1]["source"]["date"], "2025-12-24")
        for row in self.report["target_dated_bodies"]:
            self.assertEqual(row["target_number"], "昭和四十年運輸省令第三十六号")
            self.assertEqual(row["node"]["address"], ["7"])
        self.assertEqual(self.report["ndl_identity"]["exact_title_hit"]["law_id"], "0000056592")
        self.assertEqual(self.report["literal_egov_query"]["status"], 404)
        self.assertEqual(self.report["local_dependency"]["also_used_at"], ["42", "1"])
        self.assertTrue(all("限定近海船" in row["next_article_using_definition"][0]["text"] for row in sources))
        self.assertEqual(self.report["legal_applicability"], "unverified")

    def test_a_correction_wrong_target_or_wrong_independent_citation_fails(self):
        source = self.report["source_editions"][0]["node"]["text"]
        target = self.report["target_dated_bodies"][0]["node"]["text"]
        control = self.report["independent_same_term_reference"]["node"]["text"]
        official = self.report["finding"]["official"]
        self.assertEqual(mismatch(source, target, control, official), self.report["finding"])
        for source_text, target_text, comparator in (
                (source.replace("昭和三十八年", "昭和四十年"), target, control),
                (source, target.replace("限定近海船", "第一種船"), control),
                (source, target, control.replace("第七項", "第六項"))):
            with self.assertRaises(ValueError):
                mismatch(source_text, target_text, comparator, official)

    def test_certificate_rejects_an_unmatched_quote(self):
        lean, bindings = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(PROOF.read_bytes(), lean)
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(manifest["report_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        valid, output = check(PROOF, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        row = self.report["source_editions"][1]
        row["reference"]["quote"] = row["reference"]["quote"].replace("第七項", "第六項")
        mutant, bindings = generate(self.report)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "Mutant.lean"
            path.write_bytes(mutant)
            valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid, output)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires pinned official editions")
    def test_raw_sources_reproduce(self):
        self.assertEqual(json_bytes(evaluate(Path("data"), offline=True)), REPORT.read_bytes())


if __name__ == "__main__":
    unittest.main()
