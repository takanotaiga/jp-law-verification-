from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.history_company_electronic_notice import (
    NAMESPACE, evaluate, generate, match_definition, selected_item,
)
from jplaw.prove import check
from jplaw.source import json_bytes


REPORT = Path("evidence/history-company-electronic-notice.json")
PROOF = Path("evidence/cases/CompanyElectronicNoticeHistoryCertificates.lean")
MANIFEST = Path("evidence/history-company-electronic-notice-certificates.json")


class CompanyElectronicNoticeHistoryTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_brackets_bind_unique_item_and_original_source(self):
        self.assertEqual(self.report["resolved_address"], ["2", "1", "34"])
        self.assertEqual(self.report["legal_applicability"], "unverified")
        for case, (host_article, left, right) in zip(
                self.report["cases"], (("15", "2016-03-30", "2016-04-20"),
                                       ("26", "2016-05-24", "2016-06-13")), strict=True):
            with self.subTest(article=host_article):
                self.assertEqual(case["address"], [host_article, "3", "3"])
                self.assertEqual(case["reference"]["address"], ["2", "", "34"])
                before, after = case["capture_bracket"]
                self.assertEqual((before["date_jst"], after["date_jst"]), (left, right))
                self.assertLess(left, case["reference"]["asof"])
                self.assertLess(case["reference"]["asof"], right)
                self.assertEqual(case["text"], case["enactment"]["normalized_item"])
                self.assertEqual(before["item"], after["item"])
                self.assertEqual(before["item"]["text"], self.report["target"]["text"])
                self.assertEqual(case["date_api"]["status"], 400)

    def test_missing_or_nonunique_paragraph_and_item_fail_closed(self):
        target = self.report["target"]["xml"]["item"]
        parent = {"address": ["1"]}
        self.assertEqual(selected_item([parent, target]), target)
        for rows in ([target], [parent, {"address": ["2"]}, target],
                     [parent, {"address": ["1", "35"]}], [parent, target, target]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                selected_item(rows)

    def test_wrong_item_or_swapped_incorporation_clause_fails(self):
        target = self.report["target"]["text"]
        source = self.report["cases"][0]["text"]
        roles = match_definition(source, target)
        self.assertEqual(roles["head"], "電子公告")
        self.assertEqual(roles["method"]["term"], "電磁的方法")
        self.assertEqual(roles["measure"]["source_backreference"], "同号")
        self.assertEqual(roles, self.report["cases"][0]["relationship"])
        variants = [
            (source.replace("第三十四号", "第三十三号"), target),
            (source.replace("同号", "同条"), target),
            (source, target.replace("法務省令", "政令", 1)),
            (source, target.replace("不特定多数", "特定少数")),
        ]
        for mutated_source, mutated_target in variants:
            with self.subTest(source=mutated_source, target=mutated_target), self.assertRaises(ValueError):
                match_definition(mutated_source, mutated_target)

    def test_axiom_free_certificate_rejects_date_text_and_address_mutations(self):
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
            case = self.report["cases"][0]
            before = case["capture_bracket"][0]
            original_day = before["date_jst"]
            before["date_jst"] = case["reference"]["asof"]
            wrong_date, bindings = generate(self.report)
            before["date_jst"] = original_day
            original_text = before["item"]["text"]
            before["item"]["text"] += "。"
            wrong_text, text_bindings = generate(self.report)
            before["item"]["text"] = original_text
            before["item"]["address"][-1] = "35"
            wrong_address, address_bindings = generate(self.report)
            for mutant, certs in ((wrong_date, bindings), (wrong_text, text_bindings),
                                  (wrong_address, address_bindings)):
                path.write_bytes(mutant)
                valid, output = check(path, certs, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid, output)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires pinned official documents")
    def test_raw_authoritative_sources_reproduce(self):
        self.assertEqual(json_bytes(evaluate(Path("data"), offline=True)), REPORT.read_bytes())


if __name__ == "__main__":
    unittest.main()
