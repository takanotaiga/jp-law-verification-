from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from jplaw.adult_guardianship_phased import NAMESPACE, generate, replace_one, run
from jplaw.prove import check
from jplaw.source import json_bytes


REPORT = Path("evidence/adult-guardianship-phased.json")
CERTIFICATES = Path("evidence/cases/AdultGuardianshipPhasedCertificates.lean")
MANIFEST = Path("evidence/adult-guardianship-phased-certificates.json")
BASELINE = Path("evidence/counted-supplement-article-publication.json")


class AdultGuardianshipPhasedTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_linked_branches_do_not_get_catalogue_dates_as_legal_dates(self):
        self.assertEqual(self.report["promulgation"], "2026-06-24")
        self.assertEqual(self.report["relative_reference"]["promulgated_targets"], [2, 3, 4])
        self.assertEqual(self.report["phase_assignments"]["5"], "publication")
        self.assertEqual(self.report["phase_assignments"]["registry-81-application"], "early")
        self.assertEqual(self.report["phase_assignments"]["registry-81-item-1"], "general")
        editions = self.report["indexed_editions"]
        for name in ("civil-phase-early", "civil-phase-general", "civil-phase-late",
                     "registry-early-projection", "registry-general-projection", "consumer-general-projection"):
            self.assertEqual(editions[name]["catalogue_unenforced"], "○")
            self.assertTrue(editions[name]["catalogue_remarks"])
        early = editions["registry-early-projection"]["passages"]
        general = editions["registry-general-projection"]["passages"]
        self.assertEqual(early["article-81-2-application"]["text"], general["article-81-2-application"]["text"])
        self.assertNotEqual(early["article-81-2-item-1"]["text"], general["article-81-2-item-1"]["text"])

    def test_all_certificates_replay_and_mutated_boundary_or_phase_fails(self):
        lean, bindings = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(lean, CERTIFICATES.read_bytes())
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(manifest["report_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        valid, output = check(CERTIFICATES, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "Mutation.lean"
            self.assertIn(b"if conclusion < general", lean)
            path.write_bytes(lean.replace(b"if conclusion < general", b"if conclusion <= general"))
            valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid, output)
            self.assertIn("error:", output)
            self.report["phase_assignments"]["registry-81-item-1"] = "early"
            mutant, mutant_bindings = generate(self.report)
            path.write_bytes(mutant)
            valid, output = check(path, mutant_bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid, output)

    def test_substitution_must_address_one_printed_occurrence(self):
        self.assertEqual(replace_one("甲証書", "甲", "乙"), "乙証書")
        for text in ("甲の甲", "証書"):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "ambiguous"):
                replace_one(text, "甲", "乙")

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires historical evidence")
    def test_replay_from_pinned_house_and_xml_sources(self):
        with sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db:
            report = run(Path("data"), db, BASELINE.read_bytes(), offline=True)
        self.assertEqual(json_bytes(report), REPORT.read_bytes())
