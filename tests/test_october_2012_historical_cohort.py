from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.legacy_citation_comparison import capture_window
from jplaw.legacy_egov import CDX_FIELDS, captures
from jplaw.october_2012_historical_cohort import BANK, NAMESPACE, POSTAL, RECOVERED, evaluate, generate
from jplaw.postal_bank_revenue_model import audit, consensus, office_oracle
from jplaw.prove import check
from jplaw.source import json_bytes


REPORT = Path("evidence/historical-october-2012-cohort.json")
PROOF = Path("evidence/cases/October2012HistoricalCohortCertificates.lean")
MANIFEST = Path("evidence/historical-october-2012-cohort-certificates.json")
INPUTS = [Path("evidence/historical-ndl-index-gaps.json"), Path("evidence/legacy-citation-comparison.json"),
          Path("research/shared-legacy-commencement.json"), Path("research/october-2012-historical-cohort.json")]


class October2012Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(REPORT.read_bytes())
        cls.cases = {row["law"]: row for row in cls.report["cases"]}

    def test_corrected_postal_relays_and_citation_spans(self):
        self.assertEqual(self.report["source_spans"], {"revisions": 2, "spans": 4})
        self.assertEqual(self.report["counts"], {"targets": 2, "reconstructed": 2, "events": 7, "clauses": 9, "units": 5})
        self.assertTrue(all(case["status"] == RECOVERED for case in self.cases.values()))
        self.assertEqual(self.cases[POSTAL]["displays"]["before"]["day"], "2009-02-16")
        self.assertEqual(self.report["calendar"]["reform"]["date"], "2012-10-01")
        self.assertEqual(self.report["calendar"]["noncontentious"]["date"], "2013-01-01")
        self.assertEqual(self.report["calendar"]["reform"]["order_index"]["ndl_id"], "0000127210")
        relays = [row["scope"]["scope"]["main"]["articles"] for row in self.cases[POSTAL]["reviews"] if "relay" in row["scope"]]
        self.assertEqual(relays, [[[45]], [[139]], [[45]], [[172]]])

    def test_receipt_office_scope_depends_on_revenue_branch_and_affiliation(self):
        self.assertEqual(self.report["receipt_model"]["oracle_worlds"],
                         {"definition": 243, "postal_definition": 81, "office": 729, "receipt": 108})
        self.assertTrue(office_oracle(True, False, True, True, False, True))
        self.assertTrue(office_oracle(False, True, False, True, False, False))
        self.assertFalse(office_oracle(False, True, False, True, False, True))
        self.assertIsNone(consensus(office_oracle, (False, True, False, True, False, None)))
        self.assertEqual(self.report["receipt_model"]["legal_applicability"], "unverified")

    def test_source_binding_rejects_moved_parentheses_and_retyped_activity(self):
        operands = self.report["receipt_model"]["source_operands"]
        ordered = sorted(operands.values(), key=lambda r: r["span"])
        text = "".join(r["text"] for r in ordered)
        bank, postal = (self.cases[law]["independent"]["units"] for law in (BANK, POSTAL))
        self.assertEqual(audit(text, bank, postal)["source_operands"], operands)
        with self.assertRaisesRegex(ValueError, "parenthetical scope"):
            audit(text.replace("歳入代理店（", "歳入代理店）（", 1), bank, postal)
        changed = deepcopy(bank)
        changed[-1]["text"] = changed[-1]["text"].replace("為替取引", "外国為替取引")
        with self.assertRaisesRegex(ValueError, "semantic premises"):
            audit(text, changed, postal)

    def test_retained_banking_capture_restores_the_exact_indexed_payload(self):
        after = self.cases[BANK]["displays"]["after"]["source"]
        self.assertEqual(after["timestamp"], "20130120065146")
        window = {**capture_window(self.report["day"]),
                  "captures": [{"timestamp": after["timestamp"], "sha256": after["sha256"]}]}
        with TemporaryDirectory() as directory:
            root = Path(directory)
            index = root / after["cdx_archive"]
            index.parent.mkdir(parents=True)
            index.write_bytes(json_bytes([CDX_FIELDS, [after["cdx_record"][key] for key in CDX_FIELDS]]))
            (payload, provenance), = captures(root, "/htmldata/S56/S56HO059.html", window, offline=True)
            self.assertEqual(provenance, after)
            self.assertEqual(sha256(payload).hexdigest(), after["sha256"])
            self.assertEqual((root / after["archive"]).read_bytes(), payload)
            index.write_bytes(json_bytes([CDX_FIELDS, [after["cdx_record"][key] if key != "digest" else "A" * 32
                                                      for key in CDX_FIELDS]]))
            with self.assertRaisesRegex(ValueError, "capture digest differs"):
                list(captures(root, "/htmldata/S56/S56HO059.html", window, offline=True))

    def test_kernel_binds_review_and_rejects_mutated_scope(self):
        src, bindings = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(src, PROOF.read_bytes())
        self.assertEqual(bindings, manifest["bindings"])
        self.assertEqual(sha256(REPORT.read_bytes()).hexdigest(), manifest["report_sha256"])
        self.assertEqual(sha256(src).hexdigest(), manifest["lean_sha256"])
        for path, digest in manifest["kernel_inputs"].items():
            self.assertEqual(sha256(Path(path).read_bytes()).hexdigest(), digest)
        ok, log = check(PROOF, bindings, timeout=180, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(ok, log)
        for target in ("direct", "indirect", "chronology"):
            altered = deepcopy(self.report)
            if target == "chronology":
                altered["calendar"]["noncontentious"]["date"] = "2012-09-30"
            else:
                case = next(case for case in altered["cases"] if case["law"] == (BANK if target == "direct" else POSTAL))
                edited = next(row for row in case["reviews"] if ("relay" in row["scope"]) == (target == "indirect"))
                edited["scope"]["scope"]["main"]["articles"].append([int(case["citation"]["address"][0])])
            bad_source, bad_bindings = generate(altered)
            with self.subTest(target=target), TemporaryDirectory() as directory:
                proof = Path(directory) / "Mutated.lean"
                proof.write_bytes(bad_source)
                valid, _ = check(proof, bad_bindings, timeout=180, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires the archived government sources")
    def test_offline_source_replay(self):
        actual = evaluate(Path("data"), *(json.loads(p.read_bytes()) for p in INPUTS), offline=True)
        expected = {k: v for k, v in self.report.items() if k not in {"inputs", "laws"}}
        self.assertEqual(sha256(json_bytes(actual)).digest(), sha256(json_bytes(expected)).digest())
