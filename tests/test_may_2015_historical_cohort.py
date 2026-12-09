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
        self.assertEqual(report["counts"]["unresolved_causes"], {})
        self.assertEqual(len(report["laws"]), 11)
        self.assertTrue(all(row["status"] == RECOVERED for row in report["laws"]))
        self.assertEqual({row["legal_applicability"] for row in report["cases"]}, {"unverified"})
        replay, = [r["later_replay"] for r in report["cases"] if r["later_replay"]]
        self.assertEqual(replay["address"], ["3", "5_2"])
        self.assertEqual(replay["date"], "2017-04-01")
        self.assertTrue(replay["edits"][0]["old"].endswith("第二項"))
        agr, = [r for r in report["cases"] if r["law"] == "322AC0000000132"]
        closure = agr["reconciliation"]["late"]
        self.assertEqual(len(closure["changes"]), 4)
        self.assertEqual(closure["window"], ["2016-04-01", "2016-04-01"])
        self.assertEqual(closure["post_effective_display"]["day"], "2016-06-13")
        self.assertEqual(len(closure["catalogue"]["events"]), 3)

    def test_distinct_reconciliation_routes_preserve_the_observed_differences(self):
        report = read(REPORT)
        norin, = [r for r in report["cases"] if r["law"] == "413AC0000000093"]
        shoko, = [r for r in report["cases"] if r["law"] == "419AC0000000074"]
        before, after = (norin["reconciliation"][when] for when in ("early", "late"))
        self.assertEqual(before["window"], ["2013-06-19", "2014-06-19"])
        self.assertEqual(after["window"], ["2017-04-01", "2017-04-01"])
        self.assertEqual([change["address"] for change in before["changes"]], [["4", "10_2"]])
        self.assertEqual([change["address"] for change in after["changes"]], [["4", "10"]])
        self.assertEqual([x["address"] for x in norin["differences"]["archival"]], [["4", "10_2"]])
        width = shoko["reconciliation"]["width"]
        self.assertEqual(width["referred_address"], ["6", "1", "7", "2"])
        self.assertEqual(width["reference_num"], 2)
        delta, = shoko["differences"]["later_xml"]
        self.assertIn("（２）", delta["left"])
        self.assertIn("（2）", delta["right"])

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

    def test_decimal_reference_model_rejects_different_or_invalid_ordinals(self):
        namespace = "JPVerify.NumberedReferenceOracle"
        expressions = [
            ('"（２）"', "some 2"), ('"（2）"', "some 2"), ('"(３)"', "some 3"), ('"（１２）"', "some 12"),
            ('"（０２）"', "none"), ('"（0）"', "none"), ('"（二）"', "none"), ('"（2)"', "none"),
            ('"（２）の"', "none"), ('"（ 2 ）"', "none"), ('"（）"', "none"),
        ]
        certificates = []
        identifiers = []
        for literal, expected in expressions:
            name = sha256(literal.encode()).hexdigest()
            certificates.append(f"theorem cert_{name} : parenthesizedDecimal {literal} = {expected} := rfl\n#print axioms cert_{name}")
            identifiers.append(name)
        with TemporaryDirectory() as directory:
            proof = Path(directory) / "Decoder.lean"
            proof.write_text("import JPVerify.NumberedReference\n"
                             f"namespace {namespace}\nopen NumberedReference\n"
                             + "\n".join(certificates) + f"\nend {namespace}\n")
            valid, output = check(proof, identifiers, axiom_free=True, namespace=namespace)
            self.assertTrue(valid, output)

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
        laws = {"scope": "356AC0000000059", "address": "356AC0000000059", "replay": "327AC0000000187",
                "early date": "413AC0000000093", "width reference": "419AC0000000074"}
        for mutation, law in laws.items():
            with self.subTest(mutation=mutation), TemporaryDirectory() as directory:
                broken = deepcopy(report)
                choice, = [r for r in broken["cases"] if r["law"] == law]
                broken["cases"] = [choice]
                if mutation == "scope":
                    choice["scope"]["checks"][0]["review"]["scope"]["main"]["articles"].append([10])
                elif mutation == "address":
                    choice["comparison"]["article"][1]["address"] = ["1", "9"]
                elif mutation == "replay":
                    choice["later_replay"]["edits"][0]["new"] = "第六条の九"
                elif mutation == "early date":
                    choice["reconciliation"]["early"]["window"][1] = "2015-05-02"
                else:
                    choice["reconciliation"]["width"]["xml_label"] = "（3）"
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
        for mutation, diagnostic in (("cohort", "cohort recipe"), ("publication", "region differs"),
                                     ("calendar", "region differs")):
            with self.subTest(mutation=mutation):
                values = {name: read(path) for name, path in INPUTS.items()}
                if mutation == "cohort":
                    values["review"]["comparison"].pop("416AC0000000154")
                elif mutation == "publication":
                    values["review"]["later_long_term_credit_bank"]["region"]["sha256"] = "0" * 64
                else:
                    values["review"]["closures"]["publications"]["平成25年法律第45号"]["calendar"]["end"] = "DA01502"
                with self.assertRaisesRegex(ValueError, diagnostic):
                    evaluate(Path("data"), *values.values(), offline=True)
