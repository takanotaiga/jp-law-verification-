from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from jplaw.foreign_measurement_fee import (
    NAMESPACE, checked_notice_bytes, generate, gates, matrix, oracle, parse_notice, parse_quote, project, vessel_cases
)
from jplaw.prove import check
from jplaw.source import json_bytes


REPORT = Path("evidence/historical-foreign-measurement-fee.json")
PROOF = Path("evidence/cases/ForeignMeasurementFeeCertificates.lean")
MANIFEST = Path("evidence/historical-foreign-measurement-fee-certificates.json")
INDEX = Path("evidence/historical-ndl-index-gaps.json")


class ForeignMeasurementFeeTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_source_amounts_and_official_currency_quote_units(self):
        rates = [row["after"] for row in self.report["rate_notice"]["quoted_rows"]]
        self.assertEqual([(q["currency_units"], q["yen"]) for q in rates], [(1, 39), (100, 630)])
        paper, electronic = self.report["tariffs"]
        self.assertEqual([len(t["brackets"]) for t in (paper, electronic)], [18, 18])
        self.assertEqual(paper["brackets"][0]["full"]["yen"], 48700)
        self.assertEqual(electronic["brackets"][0]["full"]["yen"], 48600)
        self.assertEqual(paper["brackets"][1]["partial"], paper["brackets"][0]["partial"])
        self.assertEqual(paper["brackets"][-1]["tonnage"], [100000, None])
        self.assertEqual(self.report["checks"]["tariff_values_from_distinct_cells"], 46)
        self.assertEqual(self.report["checks"]["hypothetical_algorithm_counterexamples"], {"ceiling": 408, "nearest_ties_up": 214})
        self.assertEqual(len(list(matrix(self.report))), 432)
        self.assertEqual(len(list(gates(self.report))), 34)

    def test_unknown_case_inputs_and_positive_rate_requirement(self):
        yes = (True, True, True)
        both_unknown = (None, False, True)
        self.assertEqual(oracle(yes, 48700, (1, 39), (1, 100)), ["payment", 124871, 31])
        self.assertEqual(oracle((True, False, None), 48700, (1, 39), (1, 100)), ["outOfScope"])
        self.assertEqual(oracle(both_unknown, 48700, (1, 39), (1, 100)), ["unknown"])
        self.assertEqual(oracle(yes, 48700, (0, 39), (1, 100)), ["unknown"])
        self.assertEqual(oracle(yes, 48700, (1, 39), None), ["unknown"])
        with self.assertRaisesRegex(ValueError, "two positive"):
            parse_quote("一ソルにつき本邦通貨○円")

    def test_ship_law_exclusion_and_tariff_boundary(self):
        scope = self.report["vessel_scope"]
        self.assertEqual(scope["minimum_tonnage"], 20)
        self.assertEqual(scope["exclusion_range"], [4, 19])
        self.assertTrue(all(t["brackets"][0]["tonnage"][0] == 20 for t in self.report["tariffs"]))
        cases = {(tonnage, boat): result for _, _, tonnage, boat, _, result in vessel_cases(self.report)}
        self.assertEqual(self.report["checks"]["statutory_vessel_threshold_cases"], len(cases))
        self.assertEqual(len(cases), 15)
        self.assertEqual(cases[((19999, 1000), False)], ["outOfScope"])
        self.assertEqual(cases[((20, 1), False)], ["payment", 124871, 31])
        self.assertEqual(cases[((20, 1), True)], ["outOfScope"])
        self.assertEqual(cases[((20, 1), None)], ["unknown"])
        self.assertEqual(cases[(None, False)], ["unknown"])
        self.assertEqual(cases[((20, 0), True)], ["outOfScope"])

    def test_all_lean_certificates_are_bound_and_axiom_free(self):
        lean, bindings = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(lean, PROOF.read_bytes())
        self.assertEqual(bindings, manifest["bindings"])
        self.assertEqual(manifest["report_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        self.assertEqual(manifest["lean_sha256"], sha256(lean).hexdigest())
        for name, checksum in manifest["kernel_inputs"].items():
            self.assertEqual(sha256(Path(name).read_bytes()).hexdigest(), checksum)
        expected = {case[0] for test in (matrix, gates, vessel_cases) for case in test(self.report)}
        observed = [case for binding in bindings.values() for case in binding["cases"]]
        self.assertEqual(len(observed), len(expected))
        self.assertEqual(set(observed), expected)
        valid, message = check(PROOF, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, message)

    def test_lean_rejects_wrong_conversion_direction_and_rounding_up(self):
        self.assert_rejects_mutations("official-fees-and-amended-quotes-1", (
            ("some ⟨1, 39⟩", "some ⟨39, 1⟩"), ("⟨124871, 31⟩", "⟨124872, 31⟩")))

    def test_lean_rejects_wrong_statutory_tonnage_boundary(self):
        self.assert_rejects_mutations("ship-law-article-20-tonnage-and-boat-exclusions", (
            ("evaluateUnderShipLaw 20 (some ⟨20, 1⟩) .no", "evaluateUnderShipLaw 21 (some ⟨20, 1⟩) .no"),
            ("evaluateUnderShipLaw 20 (some ⟨20, 1⟩) .yes", "evaluateUnderShipLaw 20 (some ⟨20, 1⟩) .no")))

    def assert_rejects_mutations(self, kind, mutations):
        lean, bindings = generate(self.report)
        identifier, = [key for key, value in bindings.items() if value["kind"] == kind]
        text = lean.decode()
        header = text.split("theorem cert_", 1)[0]
        marker = f"theorem cert_{identifier}"
        theorem = marker + text.split(marker, 1)[1].split("\n\n", 1)[0]
        for original, altered in mutations:
            with self.subTest(altered=altered), TemporaryDirectory() as tmp:
                self.assertIn(original, theorem)
                poisoned = Path(tmp) / "Poisoned.lean"
                poisoned.write_text(header + theorem.replace(original, altered, 1) + f"\nend {NAMESPACE}\n", encoding="utf-8")
                verified, _ = check(poisoned, {identifier}, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(verified)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires pinned originals and pdftotext")
    def test_archived_sources_and_cross_format_notice_mutation(self):
        root = Path("data")
        rebuilt = project(root, json.loads(INDEX.read_bytes()), offline=True)
        original = {k: v for k, v in self.report.items() if k != "inputs"}
        self.assertEqual(json_bytes(rebuilt), json_bytes(original))
        html = (root / rebuilt["rate_notice"]["files"]["html"]["local"]).read_bytes()
        pdf = root / rebuilt["rate_notice"]["files"]["pdf"]["local"]
        source = subprocess.check_output(["pdftotext", "-layout", str(pdf), "-"], text=True, encoding="utf-8")
        changed = html.replace("本邦通貨六三○円".encode(), "本邦通貨六三一円".encode(), 1)
        self.assertNotEqual(html, changed)
        with self.assertRaisesRegex(ValueError, "same rate substitution"):
            parse_notice(changed, source)
        extra = (b'<script type="text/javascript" src="/_Incapsula_Resource?SWJIYLWA=abcd'
                 b'&ns=5&cb=123456" async></script>')
        expected = rebuilt["rate_notice"]["files"]["html"]["sha256"]
        with TemporaryDirectory() as tmp:
            received = Path(tmp) / "notice.html.raw"
            received.write_bytes(html.replace(b"</body>", extra + b"</body>"))
            self.assertNotEqual(sha256(received.read_bytes()).hexdigest(), expected)
            self.assertEqual(checked_notice_bytes(received, "html", expected), html)
            for poisoned in (changed.replace(b"</body>", extra + b"</body>"), html + extra,
                             html.replace(b"</body>", extra * 2 + b"</body>")):
                received.write_bytes(poisoned)
                with self.assertRaisesRegex(ValueError, "Ministry notice html digest mismatch"):
                    checked_notice_bytes(received, "html", expected)


if __name__ == "__main__":
    unittest.main()
