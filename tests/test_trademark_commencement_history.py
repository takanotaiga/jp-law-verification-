from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.prove import check
from jplaw.source import json_bytes
from jplaw.trademark_commencement_history import NAMESPACE, evaluate, generate


EVIDENCE = Path("evidence")
REPORT = EVIDENCE / "historical-trademark-commencement-stability.json"
MANIFEST = EVIDENCE / "historical-trademark-commencement-certificates.json"
PROOF = EVIDENCE / "cases/TrademarkCommencementHistoryCertificates.lean"
REVIEW = Path("research/trademark-commencement-history.json")


def read(path):
    return json.loads(path.read_bytes())


class TrademarkCommencementHistoryTests(unittest.TestCase):
    def test_trademark_article_and_three_phases(self):
        report = read(REPORT)
        self.assertEqual(report["citation"]["address"], ["29", "", ""])
        self.assertEqual(report["citation"]["asof"], "2016-12-16")
        self.assertEqual(report["phase_dates"], {"early": "2016-12-26", "privacy": "2017-05-30", "general": "2018-12-30"})
        self.assertEqual(report["before"]["article"], report["after"]["article"])
        self.assertEqual(len({o["article"]["text"] for o in report["comparison_editions"]}), 1)
        self.assertEqual(report["legal_applicability"], "unverified")
        self.assertEqual(report["implementation"]["schedule"]["early_operation"], [26, 3, 1])
        self.assertEqual(report["implementation"]["schedule"]["setting_order_catalogue"]["number"], "平成28年政令第384号")
        self.assertEqual(report["privacy_amendment"]["setting_order_catalogue"]["number"], "平成29年政令第18号")

    def test_changed_companion_provisions_and_late_archive(self):
        report = read(REPORT)
        early = report["implementation"]["early"]
        late = report["implementation"]["later"]
        self.assertEqual(early["after"]["coordinate"], [26, 3, 1])
        self.assertEqual(late["renumbered_paragraph"]["before"]["coordinate"], [38, 4, 0])
        self.assertEqual(late["renumbered_paragraph"]["after"]["coordinate"], [38, 5, 0])
        self.assertEqual([r["after"]["coordinate"][0] for r in late["other"]], [50, 70])
        self.assertEqual(report["privacy_amendment"]["change"]["after"]["coordinate"], [72, 4, 0])
        difference, = report["display_discrepancies"]
        self.assertEqual(difference["date"], "2017-01-18")
        self.assertEqual(difference["phase_date"], "2016-12-26")
        self.assertEqual(difference["displayed"], report["after"]["early_target"])
        self.assertNotEqual(difference["displayed"]["text"], difference["observed_amended_unit"]["text"])
        self.assertIn("包括的及び先進的な協定", report["successor"]["comparison"]["text"])

    def test_source_bound_proofs_and_failed_adversarial_replays(self):
        original = read(REPORT)
        lean, names = generate(original)
        manifest = read(MANIFEST)
        self.assertEqual(manifest["bindings"], names)
        self.assertEqual(lean, PROOF.read_bytes())
        self.assertEqual(manifest["report_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        self.assertEqual(manifest["lean_sha256"], sha256(lean).hexdigest())
        for name, hash_ in manifest["kernel_inputs"].items():
            self.assertEqual(sha256(Path(name).read_bytes()).hexdigest(), hash_)
        valid, output = check(PROOF, names, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        for mutation in ("reach article 29", "falsify early date", "remove version difference",
                         "change renumbering", "replace treaty identity", "corrupt older display"):
            with self.subTest(mutation=mutation), TemporaryDirectory() as directory:
                variant = deepcopy(original)
                if mutation == "reach article 29":
                    variant["implementation"]["scopes"]["early"]["scope"]["ranges"].append([[28], [30]])
                elif mutation == "falsify early date":
                    variant["phase_dates"]["early"] = "2017-02-28"
                elif mutation == "remove version difference":
                    variant["after"]["early_target"]["text"] = variant["implementation"]["early"]["after"]["text"]
                elif mutation == "change renumbering":
                    variant["implementation"]["later"]["renumbered_paragraph"]["after"]["coordinate"][1] = 6
                elif mutation == "replace treaty identity":
                    variant["successor"]["comparison"]["text"] = variant["implementation"]["schedule"]["general"]
                else:
                    variant["before"]["article"] = variant["before"]["article"][:-1]
                generated, names = generate(variant)
                modified = Path(directory) / "Variant.lean"
                modified.write_bytes(generated)
                valid, output = check(modified, names, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid, output)
                self.assertIn("mismatch", output.lower())


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires acquired official source files")
class TrademarkOfficialSourcesTests(unittest.TestCase):
    def test_reproduces_the_official_evidence_corpus(self):
        expected = read(REPORT)
        ndl, legacy = [read(EVIDENCE / file) for file in ("historical-ndl-index-gaps.json", "legacy-citation-comparison.json")]
        found = evaluate(Path("data"), ndl, legacy, read(REVIEW), offline=True)
        self.assertEqual(json_bytes(found), json_bytes({k: v for k, v in expected.items() if k != "inputs"}))

    def test_declines_altered_archive_and_modified_amendment_review(self):
        ndl, legacy = [read(EVIDENCE / file) for file in ("historical-ndl-index-gaps.json", "legacy-citation-comparison.json")]
        recipe = read(REVIEW)
        row = next(x for x in legacy["comparisons"] if x["law"] == "334AC0000000127")
        after = next(x for x in row["observations"] if x["source"]["timestamp"] == row["selected"]["after"])
        changes = deepcopy(legacy)
        changed = next(x for x in changes["comparisons"] if x["law"] == "334AC0000000127")
        replacement = next(x for x in changed["observations"] if x["source"]["timestamp"] == after["source"]["timestamp"])
        replacement["projection"]["printed_uncommenced"] = []
        with self.assertRaisesRegex(ValueError, "deferred-amendment notice differs"):
            evaluate(Path("data"), ndl, changes, recipe, offline=True)
        recipe["tpp"]["schedule"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "House source region differs"):
            evaluate(Path("data"), ndl, legacy, recipe, offline=True)

    def test_declines_unrelated_orders_and_forged_treaty_documents(self):
        ndl, legacy = [read(EVIDENCE / file) for file in ("historical-ndl-index-gaps.json", "legacy-citation-comparison.json")]
        spec = read(REVIEW)
        fabricated = deepcopy(spec)
        fabricated["treaty"]["customs_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "Customs CPTPP PDF hash differs"):
            evaluate(Path("data"), ndl, legacy, fabricated, offline=True)
        spec["tpp"]["order"] = spec["privacy"]["order"]
        with self.assertRaisesRegex(ValueError, "indexed setting order differs"):
            evaluate(Path("data"), ndl, legacy, spec, offline=True)
