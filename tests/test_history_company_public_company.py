from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.history_company_public_company import NAMESPACE, evaluate, generate, published_exclusion
from jplaw.prove import check
from jplaw.source import json_bytes


REPORT = Path("evidence/history-company-public-company.json")
PROOF = Path("evidence/cases/CompanyPublicCompanyHistoryCertificates.lean")
MANIFEST = Path("evidence/history-company-public-company-certificates.json")


class CompanyPublicCompanyHistoryTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_same_date_source_editions_and_target_dates_keep_scope(self):
        source_a, source_b = self.report["source_editions"]
        before, after = self.report["target"]["captures"]
        self.assertNotEqual(source_a["source"]["revision"], source_b["source"]["revision"])
        self.assertEqual(source_a["item"], source_b["item"])
        self.assertEqual([s["publication"]["affected_article"] for s in (source_a, source_b)], ["第八十七条", "第九十四条"])
        self.assertLess(before["date_jst"], self.report["date"])
        self.assertLess(self.report["date"], after["date_jst"])
        self.assertEqual(before["item"]["address"], ["1", "5"])
        self.assertEqual(before["item"], after["item"])
        self.assertEqual(self.report["target"]["historical_date_api"]["status"], 400)
        self.assertEqual(self.report["legal_applicability"], "unverified")

    def test_source_mutations_cannot_be_reported_as_the_same_exclusion(self):
        source, _ = self.report["source_editions"]
        wording = source["item"]["text"]
        amendment = self.report["published_exclusion"]
        directive = amendment["directive"][1]
        actual = published_exclusion(wording, directive)
        self.assertEqual(actual["role"], amendment["role"])
        for clause, edit in ((wording.replace("でないものに限る", "であるものに限る"), directive),
                             (wording, directive.replace("第十四条第九項", "第十四条第八項")),
                             (wording.replace("第二条第五号", "第二条第四号"), directive)):
            with self.assertRaises(ValueError):
                published_exclusion(clause, edit)

    def test_lean_rejects_different_same_day_source_wording(self):
        raw, bindings = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(PROOF.read_bytes(), raw)
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(manifest["report_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        valid, output = check(PROOF, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        source = self.report["source_editions"][1]
        source["item"]["text"] = source["item"]["text"].replace("でないものに限る", "であるものに限る")
        mutated, bindings = generate(self.report)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "Mutated.lean"
            path.write_bytes(mutated)
            valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid, output)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires pinned official documents")
    def test_authoritative_replay(self):
        self.assertEqual(json_bytes(evaluate(Path("data"), offline=True)), REPORT.read_bytes())


if __name__ == "__main__":
    unittest.main()
