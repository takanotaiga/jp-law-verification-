from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.history_company_notice_delegation import NAMESPACE, evaluate, generate, use_terms
from jplaw.prove import check
from jplaw.source import json_bytes


REPORT = Path("evidence/history-company-notice-delegation.json")
PROOF = Path("evidence/cases/CompanyElectronicNoticeDelegationCertificates.lean")
MANIFEST = Path("evidence/history-company-notice-delegation-certificates.json")


class CompanyNoticeDelegationTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_distinct_methods_and_publication_measure_match_independent_japanese_text(self):
        regulation = self.report["regulation"]
        relation = use_terms(regulation["method"], regulation["measure"])
        self.assertEqual(relation, self.report["relationships"])
        self.assertEqual(relation["measure_requires_method_branch"], ["222", "1", "1", "2"])
        self.assertEqual(relation["all_methods_qualification"], ["222", "2"])
        self.assertEqual(relation["measure"], ["223", "1"])
        self.assertIn("インターネットに接続された", relation["measure_additional_condition"])
        self.assertEqual(
            [row["text"] for row in self.report["ministry_comparison"]["japanese_lines"]],
            [row["text"] for row in regulation["method"] + regulation["measure"]],
        )
        self.assertEqual(self.report["commencement"]["initial_date"], "2006-05-01")
        self.assertEqual(self.report["commencement"]["edition_date"], "2016-03-01")
        self.assertEqual(self.report["legal_applicability"], "unverified")

    def test_interruption_readings_follow_each_host_continuity_duty(self):
        interruption = self.report["interruption"]
        self.assertEqual(interruption["condition_count"], 3)
        self.assertEqual(interruption["maximum_interruption_fraction"], [1, 10])
        sources = self.report["host_scopes"]
        self.assertEqual([source["article"] for source in sources], ["15", "26"])
        for source in sources:
            substitution = source["interruption_substitution"]
            continuity = next(row for row in source["units"] if row["address"] == ["5"])
            fallback = next(row for row in source["units"] if row["address"] == ["4"])
            self.assertIn("しなければならない", continuity["text"])
            self.assertIn("定めることができる", fallback["text"])
            self.assertIn("事故その他やむを得ない事由", fallback["text"])
            self.assertTrue(substitution["result"].startswith(substitution["after"]))
            self.assertIn(source["title"], substitution["result"])
        self.assertIn("同項により", sources[0]["interruption_substitution"]["result"])
        self.assertIn("同項の規定により", sources[1]["interruption_substitution"]["result"])

    def test_rewritten_rule_text_or_item_location_fails_closed(self):
        for key, index, field, content in (
                ("measure", 0, "text", "前条第一項第一号イ"),
                ("method", 5, "text", "書面を作成してはならない。"),
                ("measure", 0, "address", ["2"]),
                ("method", 5, "address", ["3"])):
            example = deepcopy(self.report["regulation"])
            row = example[key][index]
            row[field] = (row[field].replace("前条第一項第一号ロ", content)
                          if key == "measure" and field == "text" else content)
            with self.subTest(field=field, key=key), self.assertRaises(ValueError):
                use_terms(example["method"], example["measure"])

    def test_lean_rejects_mutated_delegation_and_boundary(self):
        source, bindings = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(PROOF.read_bytes(), source)
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(manifest["report_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        self.assertEqual(manifest["lean_sha256"], sha256(source).hexdigest())
        valid, output = check(PROOF, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "Mutated.lean"
            for key, field, value in (
                    ("relationships", "measure_requires_method_branch", ["222", "1", "1", "1"]),
                    ("interruption", "maximum_interruption_fraction", [1, 11])):
                variant = deepcopy(self.report)
                variant[key][field] = value
                mutant, certs = generate(variant)
                path.write_bytes(mutant)
                valid, output = check(path, certs, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid, output)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires pinned official documents")
    def test_authoritative_replay(self):
        self.assertEqual(json_bytes(evaluate(Path("data"), offline=True)), REPORT.read_bytes())


if __name__ == "__main__":
    unittest.main()
