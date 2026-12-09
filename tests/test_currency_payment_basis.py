from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.currency_payment_basis import NAMESPACE, circulars, generate, project
from jplaw.prove import check
from jplaw.source import json_bytes


REPORT = Path("evidence/historical-currency-payment-basis.json")
PROOF = Path("evidence/cases/CurrencyPaymentBasisCertificates.lean")
MANIFEST = Path("evidence/historical-currency-payment-basis-certificates.json")
NDL_REPORT = Path("evidence/historical-ndl-index-gaps.json")
FEE_REPORT = Path("evidence/historical-foreign-measurement-fee.json")


class CurrencyPaymentBasisTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_accounting_and_cash_cases_are_distinct_from_the_ship_fee_result(self):
        self.assertEqual(self.report["peru"]["accounting_unit"], [1, 100])
        self.assertEqual(self.report["peru"]["cash_grid_comparison"], [5, 100])
        self.assertIsNone(self.report["peru"]["measurement_fee_minimum_unit"])
        self.assertEqual(self.report["south_sudan"]["measurement_example"]["measurement_result"], ["unknown"])
        example = self.report["cases"][0]
        self.assertEqual(example["amount_source"]["yen"], 48700)
        self.assertEqual(example["accounting_scenario_result"], ["payment", 124871, 31])
        self.assertEqual(example["cash_scenario_result"], ["payment", 24974, 70])
        self.assertEqual(example["difference_accounting_units"], 1)
        cases = self.report["cases"]
        self.assertEqual(len(cases), 72)
        self.assertTrue(all(0 <= case["difference_accounting_units"] < 5 for case in cases))

    def test_circulars_cannot_support_a_date_outside_the_bracket_or_changed_amount(self):
        peru = self.report["peru"]
        one = " ".join(peru["2011_excerpts"])
        five = " ".join(peru["2018_excerpts"])
        result = circulars(one, five, "2016-04-01")
        self.assertEqual(result["five_cent_withdrawal_date"], "2019-01-01")
        with self.assertRaisesRegex(ValueError, "dated accounting and coin comparison"):
            circulars(one, five, "2019-01-01")
        with self.assertRaisesRegex(ValueError, "dated accounting and coin comparison"):
            circulars(one, five.replace("S/ 0,05", "S/ 0,10"), "2016-04-01")

    def test_lean_certificates_replay_at_trust_zero(self):
        lean, bindings = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(lean, PROOF.read_bytes())
        self.assertEqual(bindings, manifest["bindings"])
        self.assertEqual(manifest["report_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        self.assertEqual(manifest["lean_sha256"], sha256(lean).hexdigest())
        for name, checksum in manifest["kernel_inputs"].items():
            self.assertEqual(checksum, sha256(Path(name).read_bytes()).hexdigest())
        self.assertEqual(len(bindings), 7)
        observed = [case for record in bindings.values() for case in record["cases"]]
        self.assertEqual(len(observed), len(set(observed)))
        self.assertEqual(set(observed), {case["id"] for case in self.report["cases"]} | {
            "independent-ship-fee-rule", "nested-grid-bounds", "south-sudan-measurement-unit-unverified"})
        valid, diagnostic = check(PROOF, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, diagnostic)

    def test_lean_rejects_implicit_mapping_of_the_accounting_unit_to_ship_fees(self):
        raw, bindings = generate(self.report)
        source = raw.decode()
        old = "⟨some ⟨1, 100⟩, some ⟨5, 100⟩, none⟩"
        self.assertIn(old, source)
        with TemporaryDirectory() as tmp:
            mutated = Path(tmp) / "FalseMapping.lean"
            mutated.write_text(source.replace(old, "⟨some ⟨1, 100⟩, some ⟨5, 100⟩, some ⟨1, 100⟩⟩", 1))
            valid, _ = check(mutated, bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires pinned PDFs, HTML and OCR tools")
    def test_replay_from_originals(self):
        inputs = {name: path.read_bytes() for name, path in (("ndl_report", NDL_REPORT), ("fee_report", FEE_REPORT))}
        rebuilt = project(Path("data"), json.loads(inputs["ndl_report"]), json.loads(inputs["fee_report"]), offline=True)
        rebuilt["inputs"] = {name: sha256(raw).hexdigest() for name, raw in inputs.items()}
        self.assertEqual(json_bytes(rebuilt), REPORT.read_bytes())


if __name__ == "__main__":
    unittest.main()
