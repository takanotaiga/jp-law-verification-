from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.prove import check
from jplaw.source import json_bytes
from jplaw.sprinkler_temperature import NAMESPACE, generate, interval, run, selected_rows


REPORT = Path("evidence/sprinkler-temperature.json")
CERTIFICATES = Path("evidence/cases/SprinklerTemperatureCertificates.lean")
MANIFEST = Path("evidence/sprinkler-temperature-certificates.json")


class SprinklerTemperatureTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_fractional_and_integer_results_follow_distinct_temperature_domains(self):
        table = self.report["projection"]
        self.assertEqual(table["printed_articles"]["wax"]["number"], "5_2")
        self.assertTrue(table["printed_articles"]["wax"]["path"].endswith("/Article[7]"))
        self.assertEqual([w["twice_marked_temperature"] for w in table["fractional_witnesses"]],
                         [157, 241, 325, 407, 519])
        self.assertEqual(len(selected_rows(table["wax_table"], 156)), 1)
        self.assertEqual(selected_rows(table["wax_table"], 157), [])
        self.assertEqual(len(selected_rows(table["wax_table"], 158)), 1)
        self.assertEqual(interval("五十七度以上七十八度以下"), [57, 78, True])
        self.assertEqual(interval("七十五度未満"), [None, 75, False])
        self.assertEqual(interval("二百度以上"), [200, None, False])
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            interval("七十八度を超える場合")

    def test_proof_fails_if_fractional_witness_is_covered(self):
        code, bindings = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(manifest["report_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        self.assertEqual(CERTIFICATES.read_bytes(), code)
        valid, output = check(CERTIFICATES, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "Changed.lean"
            self.assertIn(b"some 114, some 156, true", code)
            path.write_bytes(code.replace(b"some 114, some 156, true", b"some 114, some 157, true"))
            valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid)
            self.assertIn("rfl", output)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires the pinned XML")
    def test_official_xml_replay(self):
        self.assertEqual(REPORT.read_bytes(), json_bytes(run(Path("data"), Path("data/law.db"), offline=True)))
