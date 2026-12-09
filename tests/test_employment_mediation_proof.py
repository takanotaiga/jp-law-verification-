from hashlib import sha256
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from jplaw.employment_mediation_history import EVIDENCE
from jplaw.employment_mediation_proof import LEAN, MANIFEST, NAMESPACE, generate
from jplaw.prove import check


DATA = Path("data")


class EmploymentMediationProofTests(unittest.TestCase):
    def test_manifest_covers_the_actual_absent_and_present_revision_pairs(self):
        report = json.loads(EVIDENCE.read_bytes())
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(sha256(EVIDENCE.read_bytes()).hexdigest(), manifest["report_sha256"])
        self.assertEqual(sha256(LEAN.read_bytes()).hexdigest(), manifest["module_sha256"])
        bindings = list(manifest["bindings"].values())
        missing, = [row for row in bindings if "principal_index_count" in row]
        self.assertEqual(missing["target_revision"], report["same_day_bodies"][0]["revision"])
        self.assertEqual(missing["target_sha256"], report["same_day_bodies"][0]["sha256"])
        self.assertGreater(missing["principal_index_count"], 80)
        positive = [row for row in bindings if "source" in row]
        self.assertEqual(len(positive), 10)
        self.assertEqual(len({tuple(row["source"][0:2]) for row in positive}), 5)
        dated, = [row for row in positive if row["date_selected_for_citation"]]
        self.assertEqual(dated["source"][0], report["reviewed_references"][-1]["source"]["revision"])

    @unittest.skipUnless((DATA / "api/employment-mediation").exists(), "requires cached official replies")
    def test_lean_replay_rejects_an_inverted_negative_witness(self):
        if not shutil.which("lean") or not Path(".lake/build/lib/lean/JPVerify/HistoricalCitation.olean").exists():
            self.skipTest("requires the Lean toolchain and built project")
        manifest = json.loads(MANIFEST.read_bytes())
        lean, bindings = generate(DATA, json.loads(EVIDENCE.read_bytes()))
        self.assertEqual(lean, LEAN.read_bytes())
        self.assertEqual(set(bindings), set(manifest["bindings"]))
        ok, log = check(LEAN, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(ok, log)
        self.assertIn(b" = false := by decide", lean)
        with TemporaryDirectory() as directory:
            mutation = Path(directory) / "Mutated.lean"
            mutation.write_bytes(lean.replace(b" = false := by decide", b" = true := by decide", 1))
            ok, log = check(mutation, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertFalse(ok)
        self.assertIn("tactic 'decide' proved that the proposition", log)
