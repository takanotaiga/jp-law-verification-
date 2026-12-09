from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.foreign_measurement_tariff import NAMESPACE, generate, lean_input, oracle, project, selection_rules, worlds
from jplaw.history_target_refresh import read_history_body
from jplaw.prove import check
from jplaw.source import json_bytes


BASE = Path("evidence/historical-foreign-measurement-fee.json")
REPORT = Path("evidence/historical-foreign-measurement-tariff.json")
PROOF = Path("evidence/cases/ForeignMeasurementTariffCertificates.lean")
MANIFEST = Path("evidence/historical-foreign-measurement-tariff-certificates.json")


class ForeignMeasurementTariffTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())
        self.cases = dict(worlds(self.report))

    def result(self, name):
        return oracle(self.report, self.cases[name])[0]

    def test_schedule_boundaries_and_deeming(self):
        self.assertEqual(self.report["case_counts"], {"boundary": 432, "collection": 72, "control": 16})
        self.assertEqual(self.result("boundary:0:1:-1:newMeasurement:None"), ["outOfScope"])
        self.assertEqual(self.result("boundary:0:1:0:partialRemeasurement:False"), ["fee", 31500, "actual"])
        self.assertEqual(self.result("boundary:0:1:0:partialRemeasurement:True"), ["fee", 48700, "actual"])
        self.assertEqual(self.result("boundary:1:1:0:partialRemeasurement:True"), ["fee", 48600, "actual"])
        self.assertEqual(self.result("control:deeming-unknown"), ["unknown"])
        self.assertEqual(self.report["schedule_comparisons"]["partial"]["same_fee_in_both_schedules"], 2)
        self.assertEqual(self.report["schedule_comparisons"]["full"]["paper_minus_electronic_range"], [100, 1800])

    def test_indeterminable_tonnage_and_case_eligibility_are_separate(self):
        self.assertEqual(self.result("collection:withdrawnForApplicantReasons:True:newMeasurement:None:False"),
                         ["fee", 78500, "planned"])
        self.assertEqual(self.result("collection:noLongerRequired:True:fullRemeasurement:None:False"),
                         ["fee", 1317200, "registered"])
        self.assertEqual(self.result("collection:noLongerRequired:True:fullRemeasurement:None:True"),
                         ["fee", 48700, "actual"])
        self.assertEqual(self.result("collection:noLongerRequired:False:newMeasurement:None:False"), ["outOfScope"])
        self.assertEqual(self.result("collection:noLongerRequired:None:newMeasurement:None:False"), ["unknown"])
        for label in ("unknown-eligibility-with-plan", "indeterminable-on-completion", "missing-plan",
                      "missing-registration", "invalid-reported-tonnage"):
            self.assertEqual(self.result("control:" + label), ["unknown"])

    def test_kernel_checks_all_bound_artifacts_without_axioms(self):
        lean, bindings = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(lean, PROOF.read_bytes())
        self.assertEqual(bindings, manifest["bindings"])
        self.assertEqual(manifest["report_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        self.assertEqual(manifest["lean_sha256"], sha256(lean).hexdigest())
        self.assertEqual(self.report["fee_report_sha256"], sha256(BASE.read_bytes()).hexdigest())
        for name, checksum in manifest["kernel_inputs"].items():
            self.assertEqual(sha256(Path(name).read_bytes()).hexdigest(), checksum)
        labels = [case for binding in bindings.values() for case in binding["cases"]]
        expected = self.cases.keys() | {"compare-paper-and-electronic", "monotone-tariff-amounts"}
        self.assertEqual(set(labels), expected)
        self.assertEqual(len(labels), len(expected))
        valid, diagnostic = check(PROOF, bindings, timeout=160, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, diagnostic)

    def test_kernel_rejects_wrong_fee_cell_and_deeming(self):
        lean, bindings = generate(self.report)
        case = "boundary:0:1:0:partialRemeasurement:True"
        identifier, = [key for key, value in bindings.items()
                       if case in value["cases"]]
        source = lean.decode()
        header = source.split("theorem cert_", 1)[0]
        marker = f"theorem cert_{identifier}"
        theorem = marker + source.split(marker, 1)[1].split("\n\n", 1)[0]
        facts = lean_input(self.cases[case])
        mutations = [("fee cell", header.replace("48700, 31500", "48600, 31500", 1), theorem),
                     ("deeming", header, theorem.replace(facts, facts.replace(".partialRemeasurement .yes",
                                                                            ".partialRemeasurement .no"), 1))]
        for label, mutated_header, mutated_theorem in mutations:
            with self.subTest(label=label), TemporaryDirectory() as tmp:
                self.assertNotEqual(header + theorem, mutated_header + mutated_theorem)
                candidate = Path(tmp) / "Poisoned.lean"
                candidate.write_text(mutated_header + mutated_theorem + f"\nend {NAMESPACE}\n", encoding="utf-8")
                valid, _ = check(candidate, {identifier}, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires the pinned dated XML")
    def test_source_replay_and_condition_mutation(self):
        base = json.loads(BASE.read_bytes())
        rebuilt = project(Path("data"), base, offline=True)
        self.assertEqual(json_bytes(rebuilt), json_bytes({k: v for k, v in self.report.items() if k != "fee_report_sha256"}))
        raw = read_history_body(Path("data"), rebuilt["sources"][0]["revision"])[1]
        poisoned = raw.replace("測度著手後ナルトキ".encode(), "測度著手前ナルトキ".encode(), 1)
        self.assertNotEqual(raw, poisoned)
        with self.assertRaisesRegex(ValueError, "tariff selection or collection"):
            selection_rules(poisoned, rebuilt["tariffs"])
        table, electronic = rebuilt["tariffs"]
        note, fallback = table["remarks"]
        mutated = {**table, "remarks": [{**note, "text": note["text"].replace("船体主部全部", "船体主部一部")}, fallback]}
        with self.assertRaisesRegex(ValueError, "tariff remarks"):
            selection_rules(raw, [mutated, electronic])


if __name__ == "__main__":
    unittest.main()
