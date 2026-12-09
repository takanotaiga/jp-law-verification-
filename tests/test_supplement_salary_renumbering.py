from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.prove import check
from jplaw.source import json_bytes
from jplaw.supplement_salary_renumbering import NAMESPACE, evaluate, generate


BASELINE = Path("evidence/supplement-salary-amendment-replay.json")
REPORT = Path("evidence/supplement-salary-renumbering.json")
PROOF = Path("evidence/cases/SalarySupplementRenumbering.lean")
MANIFEST = Path("evidence/supplement-salary-renumbering-certificates.json")


class SalarySupplementRenumberingTests(unittest.TestCase):
    def setUp(self):
        self.result = json.loads(REPORT.read_bytes())

    def test_published_edits_reproduce_numbered_targets_in_dated_editions(self):
        stages = self.result["stages"]
        self.assertEqual([stage["commencement_date"] for stage in stages],
                         ["2006-04-01", "2009-04-01", "2013-01-01", "2015-04-01"])
        self.assertIn("政令第75号", stages[1]["implementing_order_catalogue"]["announcement"])
        self.assertIn("同日前の退職", stages[1]["savings"][1])
        self.assertIn("行政執行法人ごとに", stages[3]["savings"][1])
        self.assertEqual([view["numbered_targets"] for view in self.result["archived_displays"]],
                         [["2_3", "6_4.4.3"], ["2_4", "6_4.4.6"], ["2_4", "6_4.4.6"], ["2_4", "6_4.4.5"]])
        self.assertEqual(len({view["total_article"]["text"] for view in self.result["archived_displays"]}), 1)
        self.assertIn("百分の六に相当する額", self.result["archived_displays"][2]["adjustment_item"][0]["text"])
        self.assertIn("百分の八に相当する額", self.result["archived_displays"][3]["adjustment_item"][0]["text"])
        self.assertEqual(self.result["bulk"]["text"], stages[-1]["after_text"])
        self.assertEqual(self.result["residual_text_differences"], 0)

    def test_lean_rejects_an_incorrect_archived_reference(self):
        source, bindings = generate(self.result)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(PROOF.read_bytes(), source)
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(manifest["lean_sha256"], sha256(source).hexdigest())
        self.assertEqual(manifest["report_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        self.assertEqual(len(bindings), self.result["text_comparisons"])
        valid, output = check(PROOF, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        with TemporaryDirectory() as directory:
            view = self.result["archived_displays"][1]
            view["text"] = view["text"].replace("第六条の四第四項第六号", "第六条の四第四項第五号")
            source, bindings = generate(self.result)
            path = Path(directory) / "Mutated.lean"
            path.write_bytes(source)
            valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid, output)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires authoritative sources")
    def test_all_official_sources_replay(self):
        self.assertEqual(json_bytes(evaluate(Path("data"), BASELINE.read_bytes(), offline=True)), REPORT.read_bytes())


if __name__ == "__main__":
    unittest.main()
