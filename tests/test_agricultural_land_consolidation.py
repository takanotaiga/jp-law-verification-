from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.agricultural_land_consolidation import CITE, NAMESPACE, evaluate, generate, tax_substitutions
from jplaw.prove import check
from jplaw.source import json_bytes


COHORT = Path("evidence/agricultural-land-consolidation-source-cases.json")
REPORT = Path("evidence/agricultural-land-consolidation.json")
LEAN = Path("evidence/cases/AgriculturalLandConsolidation.lean")
MANIFEST = Path("evidence/agricultural-land-consolidation-certificates.json")


class AgriculturalLandConsolidationTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_same_day_exact_sources_and_selected_editions_differ(self):
        self.assertEqual(self.report["pairs_reviewed"], 3)
        self.assertEqual(self.report["positive_legal_defects"], 0)
        target = self.report["target"]
        self.assertEqual([r["article"] for r in target["removed_articles"]],
                         ["11_11", "11_12", "11_13", "11_14", "11_15"])
        self.assertEqual(target["selected_article_paths"], [])
        self.assertEqual((target["previous"]["date"], target["selected"]["date"]), ("2020-03-31", "2020-04-01"))
        self.assertIn("令和元年度末をもって廃止された",
                      self.report["publications"]["ministry_implementation_report"]["quote"])
        for row in self.report["same_day_intermediate_sources"]:
            self.assertIn(CITE, row["text"])
            self.assertEqual(row["reference"]["new_nonpresent_targets"][0]["revision"], target["selected"]["revision"])
        coop = self.report["cooperative"]
        self.assertIn(CITE, coop["deleted_item"]["text"])
        self.assertTrue(coop["selected"]["revision"].endswith("502AC0000000008"))
        self.assertTrue(coop["amendment_stage"]["revision"].endswith("501AC0000000012"))
        self.assertIn("前二号", coop["former_items"][2]["text"])
        self.assertIn("前号", coop["selected_items"][1]["text"])

    def test_tax_main_and_explicitly_former_transitional_reference_are_distinct(self):
        tax = self.report["local_tax"]
        self.assertIn(CITE, tax["before"]["text"])
        self.assertNotIn(CITE, tax["selected"]["text"])
        self.assertEqual(tax["selected"]["text"], tax["replayed"])
        self.assertEqual(tax["selected"]["text"], tax["amendment_stage"]["text"])
        self.assertTrue(tax["selected"]["source"]["revision"].endswith("502AC0000000005"))
        self.assertTrue(tax["amendment_stage"]["source"]["revision"].endswith("431AC0000000002"))
        transfer = tax["explicit_former_law_transfer"]
        self.assertEqual(transfer["address"], ["10", "6"])
        self.assertEqual(transfer["xml_text"], transfer["published_text"])
        self.assertIn("改正前の農業経営基盤強化促進法第十一条の十四", transfer["xml_text"])
        self.assertIn("なお従前の例による", self.report["publications"]["tax"]["acquisition_savings"][1])

    def test_tax_parser_requires_both_boundaries_and_all_edits(self):
        source = self.report["publications"]["tax"]["directive"][1]
        self.assertEqual([list(pair) for pair in tax_substitutions(source)], self.report["publications"]["tax"]["edits"])
        for changed in (source.replace("、同条第一項中", "、同条第三項中"),
                        source.replace("、同条第二項中", "、同条第三項中"),
                        source.replace("「それぞれ」を削り、", "「それぞれ」は作業中。")):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                tax_substitutions(changed)

    def test_lean_rejects_the_prior_tax_sentence_as_the_selected_one(self):
        lean, bindings = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(LEAN.read_bytes(), lean)
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(manifest["report_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        self.assertEqual(manifest["lean_sha256"], sha256(lean).hexdigest())
        valid, output = check(LEAN, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        with TemporaryDirectory() as directory:
            tax = self.report["local_tax"]
            tax["selected"]["text"] = tax["before"]["text"]
            lean, bindings = generate(self.report)
            path = Path(directory) / "Mutated.lean"
            path.write_bytes(lean)
            valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid, output)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires archived XML and promulgated texts")
    def test_source_comparison_and_publication_replay(self):
        self.assertEqual(json_bytes(evaluate(Path("data"), COHORT.read_bytes(), offline=True)), REPORT.read_bytes())


if __name__ == "__main__":
    unittest.main()
