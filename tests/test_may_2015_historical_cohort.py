from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.may_2015_historical_cohort import NAMESPACE, RECOVERED, evaluate, generate
from jplaw.numbered_article import archive_article
from jplaw.prove import check
from jplaw.source import json_bytes


EVIDENCE = Path("evidence")
REPORT = EVIDENCE / "historical-may-2015-cohort.json"
MANIFEST = EVIDENCE / "historical-may-2015-cohort-certificates.json"
PROOF = EVIDENCE / "cases/May2015HistoricalCohortCertificates.lean"
INPUTS = {"ndl_report": EVIDENCE / "historical-ndl-index-gaps.json", "captures": EVIDENCE / "legacy-citation-comparison.json",
          "shared_review": Path("research/shared-legacy-commencement.json"), "review": Path("research/may-2015-historical-cohort.json")}


def read(path):
    return json.loads(path.read_bytes())


class May2015HistoricalCohortTests(unittest.TestCase):
    def test_every_citation_is_reported_and_the_ledger_records_only_recoveries(self):
        report = read(REPORT)
        self.assertEqual(report["counts"]["citations"], 11)
        self.assertEqual(report["counts"]["numbered_units"], 498)
        self.assertEqual(report["counts"]["catalogue_events"], 41)
        self.assertEqual(report["counts"]["clause_reviews"], 55)
        self.assertEqual({r["law"] for r in report["cases"] if r["status"] == "unverified"},
                         {"322AC0000000132", "413AC0000000093", "419AC0000000074"})
        self.assertEqual(len(report["laws"]), 8)
        self.assertTrue(all(row["status"] == RECOVERED for row in report["laws"]))
        self.assertEqual({row["legal_applicability"] for row in report["cases"]}, {"unverified"})
        replay, = [r["later_replay"] for r in report["cases"] if r["later_replay"]]
        self.assertEqual(replay["address"], ["3", "5_2"])
        self.assertEqual(replay["date"], "2017-04-01")
        self.assertTrue(replay["edits"][0]["old"].endswith("第二項"))

    def test_legacy_flattening_preserves_nested_legal_number(self):
        report = read(REPORT)
        for case in report["cases"]:
            units = [u["address"] for u in case["comparison"]["article"]]
            for side in ("before", "after"):
                self.assertEqual([row["address"] for row in case["displays"][side]["units"]], units)
        legacy = read(INPUTS["captures"])
        row, = [r for r in legacy["comparisons"] if r["law"] == "324AC0000000181" and r["citation"]["asof"] == "2015-05-01"]
        original = row["observations"][0]["projection"]
        article = archive_article(original, "9_8")
        self.assertIn(["6", "1", "7", "2"], [u["address"] for u in article])
        variant = deepcopy(original)
        item = next(u for p in variant["units"] for u in p["children"] if u["label"] == "一の二")
        item["label"] = "六"
        with self.assertRaisesRegex(ValueError, "label differs"):
            archive_article(variant, "9_8")

    def test_evidence_and_kernel_reject_changed_scope_address_and_replay(self):
        report = read(REPORT)
        source, bindings = generate(report)
        manifest = read(MANIFEST)
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(PROOF.read_bytes(), source)
        self.assertEqual(sha256(source).hexdigest(), manifest["lean_sha256"])
        self.assertEqual(sha256(REPORT.read_bytes()).hexdigest(), manifest["report_sha256"])
        for name, digest in manifest["kernel_inputs"].items():
            self.assertEqual(sha256(Path(name).read_bytes()).hexdigest(), digest)
        valid, output = check(PROOF, bindings, timeout=180, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        for mutation in ("scope", "address", "replay"):
            with self.subTest(mutation=mutation), TemporaryDirectory() as directory:
                broken = deepcopy(report)
                law = "327AC0000000187" if mutation == "replay" else "356AC0000000059"
                choice, = [r for r in broken["cases"] if r["law"] == law]
                broken["cases"] = [choice]
                if mutation == "scope":
                    choice["scope"]["checks"][0]["review"]["scope"]["main"]["articles"].append([10])
                elif mutation == "address":
                    choice["comparison"]["article"][1]["address"] = ["1", "9"]
                else:
                    choice["later_replay"]["edits"][0]["new"] = "第六条の九"
                content, identifiers = generate(broken)
                candidate = Path(directory) / "Variant.lean"
                candidate.write_bytes(content)
                valid, output = check(candidate, identifiers, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid, output)
                self.assertIn("mismatch", output.lower())


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires cached official and archival files")
class May2015SourceTests(unittest.TestCase):
    def test_real_sources_reproduce_the_full_cohort_report(self):
        report = evaluate(Path("data"), *(read(path) for path in INPUTS.values()), offline=True)
        report["inputs"] = {name: sha256(p.read_bytes()).hexdigest() for name, p in INPUTS.items()}
        report["laws"] = [{"law": case["law"], "citation": case["citation"], "status": RECOVERED} for case in report["cases"]
                          if case["status"] == RECOVERED]
        self.assertEqual(json_bytes(report), REPORT.read_bytes())

    def test_missing_cohort_member_and_altered_original_are_rejected(self):
        for mutation, diagnostic in (("cohort", "cohort recipe"), ("publication", "region differs")):
            with self.subTest(mutation=mutation):
                values = {name: read(path) for name, path in INPUTS.items()}
                if mutation == "cohort":
                    values["review"]["comparison"].pop("416AC0000000154")
                else:
                    values["review"]["later_long_term_credit_bank"]["region"]["sha256"] = "0" * 64
                with self.assertRaisesRegex(ValueError, diagnostic):
                    evaluate(Path("data"), *values.values(), offline=True)
