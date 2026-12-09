from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.agricultural_mechanization_repeal import NAMESPACE, evaluate, generate, target_addresses
from jplaw.prove import check
from jplaw.source import json_bytes


BASELINE = Path("evidence/history-source-context-audit.json")
REPORT = Path("evidence/agricultural-mechanization-repeal.json")
LEAN = Path("evidence/cases/AgriculturalMechanizationRepeal.lean")
MANIFEST = Path("evidence/agricultural-mechanization-certificates.json")


class AgriculturalMechanizationRepealTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_exact_range_preserves_the_distinct_contribution_savings(self):
        result = target_addresses(self.report["current_tax_item"]["text"])
        self.assertEqual(result, self.report["range"])
        self.assertEqual(result["addresses"], [["16", "1", item] for item in ("1", "3", "4", "5")])
        targets = self.report["former_targets"]
        self.assertEqual([row["address"] for row in targets["selected_items"]],
                         [["1", item] for item in ("1", "3", "4", "5")])
        self.assertEqual(targets["article_16_item_2_in_savings"]["address"], ["1", "2"])
        before, boundary = targets["asof_responses"]
        self.assertEqual(before["article"], boundary["article"])
        self.assertEqual((before["date"], before["labels"]["repeal_status"]), ("2018-03-31", "None"))
        self.assertEqual((boundary["date"], boundary["labels"]["repeal_status"]), ("2018-04-01", "Repeal"))

    def test_tax_and_research_edits_reproduce_official_editions(self):
        tax = self.report["tax_replay"]
        pubs = self.report["publications"]
        self.assertEqual(tax["replayed_text"], tax["amended"]["text"])
        self.assertEqual(tax["replayed_text"], self.report["current_tax_item"]["text"])
        self.assertNotIn("廃止前", tax["before"]["text"])
        self.assertEqual(pubs["tax"]["effective_date"], pubs["repeal"]["effective_date"])
        self.assertIn("第二十一号の改正規定", pubs["tax"]["same_article_exception"][1])
        self.assertIn("施行日前の不動産の取得", pubs["tax"]["application"][1])
        research = self.report["research_act_replay"]
        self.assertEqual(len(research["projected"]), len(research["after"]["article"]))
        self.assertTrue(all(row["text"] == other["text"] and row["address"] == other["address"]
                            for row, other in zip(research["projected"], research["after"]["article"], strict=True)))
        old_item, = [row["text"] for row in research["before"]["article"] if row["address"] == ["1", "1"]]
        new_item, = [row["text"] for row in research["after"]["article"] if row["address"] == ["1", "1"]]
        self.assertIn("次項に規定する業務に該当するものを除く", old_item)
        self.assertIn("検査（農機具についての検査に限る。）", new_item)

    def test_ordinance_repeats_the_range_and_limits_delegated_properties(self):
        rule = self.report["delegated_ordinance"]
        self.assertEqual(rule["address"], "37_9_5")
        self.assertIn(rule["statutory_delegation"], self.report["current_tax_item"]["text"])
        self.assertEqual(rule["incorporated_former_range"]["addresses"], self.report["range"]["addresses"])
        self.assertEqual([entry["text"] for entry in rule["excluded_property"]],
                         ["事務所の用に供する不動産", "宿舎の用に供する不動産"])
        before, after, recorded = rule["views"]
        self.assertNotIn("廃止前", before["article"][0]["text"])
        self.assertIn("以下この条において", after["article"][0]["text"])
        self.assertEqual(after["article"], recorded["article"])
        self.assertEqual(before["article"][1:], after["article"][1:])

    def test_reversed_duplicated_or_undated_ranges_fail_closed(self):
        body = self.report["current_tax_item"]["text"]
        for changed in (body.replace("第三号から第五号", "第五号から第三号"),
                        body.replace("第一号及び第三号から", "第三号及び第三号から"),
                        body.replace("廃止前の", "")):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                target_addresses(changed)

    def test_lean_rejects_inclusion_of_the_separately_saved_item(self):
        source, bindings = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(LEAN.read_bytes(), source)
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(manifest["report_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        self.assertEqual(manifest["lean_sha256"], sha256(source).hexdigest())
        self.assertEqual(manifest["lean_toolchain_sha256"], sha256(Path("lean-toolchain").read_bytes()).hexdigest())
        valid, output = check(LEAN, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        with TemporaryDirectory() as directory:
            self.report["former_targets"]["selected_items"][1]["address"][-1] = "2"
            source, bindings = generate(self.report)
            path = Path(directory) / "Mutated.lean"
            path.write_bytes(source)
            valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid, output)

    def test_lean_rejects_removing_the_office_exclusion(self):
        source, bindings = generate(self.report)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "Mutated.lean"
            path.write_bytes(source.replace(b"businessUse && !office && !housing", b"businessUse && !housing"))
            valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid, output)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires pinned official publications")
    def test_all_official_sources_replay(self):
        self.assertEqual(json_bytes(evaluate(Path("data"), BASELINE.read_bytes(), offline=True)), REPORT.read_bytes())


if __name__ == "__main__":
    unittest.main()
