from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from jplaw.okinawa_hotel_appendix import NAMESPACE, generate, project
from jplaw.prove import check
from jplaw.source import digest, json_bytes


BASELINE = Path("evidence/numbered-appendix-references.json")
REPORT = Path("evidence/okinawa-hotel-appendix.json")
LEAN = Path("evidence/cases/OkinawaHotelAppendixCertificates.lean")
MANIFEST = Path("evidence/okinawa-hotel-appendix-certificates.json")


class OkinawaHotelAppendixTest(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_archived_amendment_preserves_deletion_and_transitional_context(self):
        deletion = self.report["deletion"]
        self.assertEqual(deletion["schedule_interval"], [1, 3])
        self.assertIn(["CA00223", "別表第一から別表第三までを削る。"], deletion["enacting_block"])
        self.assertEqual(deletion["enacting_block"][0][0], "AA00001")
        self.assertEqual(deletion["enacting_block"][-1][0], "CA00223")
        transition = dict(deletion["relevant_supplementary_block"])
        self.assertIn("施行日から三年間", transition["DA00231"])
        self.assertTrue(transition["DA00244"].endswith("政令で定める。"))
        self.assertIn("増築又は改築", self.report["creation"]["clauses"]["DA00038"])
        self.assertEqual(self.report["ordinance"]["express_schedule_addresses"], [[1, 7, 2], [3, 4, 3]])
        self.assertEqual(self.report["current_act"]["active_direct_appendix_paths"], [])
        self.assertEqual(self.report["commencement"]["date"], "1993-04-01")
        self.assertEqual(self.report["legal_applicability"], "unverified")

    def test_proof_rejects_changed_deletion_range_or_an_existing_appendix(self):
        source, bindings = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(LEAN.read_bytes(), source)
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(manifest["report_sha256"], digest(REPORT))
        self.assertEqual(manifest["lean_sha256"], sha256(source).hexdigest())
        self.assertEqual(manifest["lean_toolchain_sha256"], digest(Path("lean-toolchain")))
        accepted, diagnostic = check(LEAN, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(accepted, diagnostic)
        shorter, present = deepcopy(self.report), deepcopy(self.report)
        shorter["deletion"]["schedule_interval"] = [1, 2]
        present["current_act"]["active_direct_appendix_paths"] = ["/Law[1]/LawBody[1]/AppdxTable[1]"]
        with TemporaryDirectory() as temp:
            candidate = Path(temp) / "Mutation.lean"
            for mutation in (shorter, present):
                invalid, changed = generate(mutation)
                candidate.write_bytes(invalid)
                accepted, diagnostic = check(candidate, changed, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(accepted, diagnostic)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires the original publication caches")
    def test_raw_sources_and_both_enactments_replay(self):
        with sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db:
            observed = project(Path("data"), db, BASELINE, offline=True)
        self.assertEqual(json_bytes(observed), REPORT.read_bytes())
