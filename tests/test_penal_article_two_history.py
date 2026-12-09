from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.penal_article_two_history import NAMESPACE, evaluate, generate, selector_main_operands
from jplaw.prove import check
from jplaw.source import json_bytes


EVIDENCE = Path("evidence")
REPORT = EVIDENCE / "historical-penal-article-two-stability.json"
MANIFEST = EVIDENCE / "historical-penal-article-two-certificates.json"
PROOF = EVIDENCE / "cases/PenalArticleTwoHistoryCertificates.lean"
REVIEW = Path("research/penal-article-two-history.json")


def read(path):
    return json.loads(path.read_bytes())


class PenalArticleTwoHistoryTests(unittest.TestCase):
    def test_article_body_and_numbering_cross_edition(self):
        report = read(REPORT)
        self.assertEqual(report["counts"], {"captures": 4, "distinct_payloads": 3, "units": 9,
            "amendment_enactments": 5, "direct_clauses": 5, "indirect_clauses": 1})
        self.assertEqual(report["citation"]["asof"], "2014-12-01")
        self.assertEqual(report["citation"]["address"], ["2", "", ""])
        expected = [(unit["address"], unit["text"]) for unit in report["comparison"]["units"]]
        self.assertEqual([a for a, _ in expected], [[1, i] for i in range(9)])
        self.assertEqual(expected[1][1], "削除")
        for bracket in ("early_bracket", "citation_bracket"):
            for side in ("before", "after"):
                found = report[bracket][side]["units"]
                self.assertEqual([(r["address"], r["text"]) for r in found], expected)
                self.assertTrue(all(len(r["anchor"]) == 79 for r in found))
        self.assertEqual(report["legal_applicability"], "unverified")

    def test_chronology_and_indirect_amendment_are_source_bound(self):
        data = read(REPORT)
        self.assertEqual([row["asof_status"] for row in data["amendments"]],
                         ["commenced", "commenced", "pending", "commenced", "pending"])
        self.assertEqual([row["calendar"]["fixed_window"][0] for row in data["amendments"]],
                         ["2010-04-27", "2011-07-14", "2016-06-01", "2014-05-20", "2016-06-23"])
        pending = data["amendments"][2]
        self.assertEqual(pending["calendar"]["corroboration"]["kind"], "dependent-original")
        self.assertIn("平成二十五年法律第四十九号", pending["calendar"]["corroboration"]["text"])
        indirect = data["amendments"][3]["indirect"]
        self.assertEqual(indirect["scope"]["supplement"]["articles"], [[5]])
        self.assertTrue(indirect["retained_publisher_placeholder"])
        last = data["amendments"][-1]
        self.assertEqual(last["calendar"]["phase"], 2)
        clause, = [r for r in last["calendar"]["exceptions"] if r["number"] == 2]
        self.assertEqual(clause["main_operands"], [1, 3, 5, 8])

    def test_selector_ignores_nested_operands_and_preserves_relative_uncertainty(self):
        self.assertEqual(selector_main_operands(
            "第一条（刑事訴訟法第三条に限る。）、第三条及び第八条の規定並びに附則第二条の規定"), [1, 3, 8])
        self.assertEqual(selector_main_operands("附則第三条の規定"), [])
        with self.assertRaisesRegex(ValueError, "relative selector"):
            selector_main_operands("第一条から第三条までの規定")

    def test_lean_proofs_and_mutations(self):
        original = read(REPORT)
        source, names = generate(original)
        manifest = read(MANIFEST)
        self.assertEqual(source, PROOF.read_bytes())
        self.assertEqual(manifest["bindings"], names)
        self.assertEqual(manifest["report_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        self.assertEqual(manifest["lean_sha256"], sha256(source).hexdigest())
        for file, digest in manifest["kernel_inputs"].items():
            self.assertEqual(digest, sha256(Path(file).read_bytes()).hexdigest())
        valid, log = check(PROOF, names, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, log)
        for scenario in ("deleted item restored", "scope reaches the article", "division touches the article",
                         "pending date moved inside bracket", "indirect amendment reaches main text"):
            with self.subTest(scenario=scenario), TemporaryDirectory() as directory:
                report = deepcopy(original)
                if scenario == "deleted item restored":
                    report["early_bracket"]["before"]["units"][1]["text"] = "文言"
                elif scenario == "scope reaches the article":
                    report["amendments"][0]["main"]["scope"]["ranges"].append([[1], [3]])
                elif scenario == "division touches the article":
                    report["amendments"][2]["main"]["compound_insertions"][0]["containing_divisions"] = [1, 1]
                elif scenario == "pending date moved inside bracket":
                    report["amendments"][2]["calendar"]["fixed_window"] = ["2014-10-01"] * 2
                else:
                    report["amendments"][3]["indirect"]["scope"]["main"]["articles"].append([2])
                variant, names = generate(report)
                proof = Path(directory) / "Variant.lean"
                proof.write_bytes(variant)
                valid, log = check(proof, names, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid, log)
                self.assertIn("mismatch", log.lower())


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires acquired official source documents")
class PenalArticleTwoOfficialTests(unittest.TestCase):
    def test_rebuild_from_original_documents(self):
        ndl = read(EVIDENCE / "historical-ndl-index-gaps.json")
        legacy = read(EVIDENCE / "legacy-citation-comparison.json")
        original = read(REPORT)
        spec = read(REVIEW)
        result = evaluate(Path("data"), ndl, legacy, spec, offline=True)
        self.assertEqual(json_bytes(result), json_bytes({k: v for k, v in original.items() if k != "inputs"}))

    def test_reject_missing_amendment_and_truncated_compound_insertion(self):
        ndl = read(EVIDENCE / "historical-ndl-index-gaps.json")
        legacy = read(EVIDENCE / "legacy-citation-comparison.json")
        incomplete = read(REVIEW)
        incomplete["amendments"].pop()
        with self.assertRaisesRegex(ValueError, "complete NDL amendment interval"):
            evaluate(Path("data"), ndl, legacy, incomplete, offline=True)
        truncated = read(REVIEW)
        truncated["amendments"][2]["compound_insertions"][0]["end"] = "CA00031"
        with self.assertRaisesRegex(ValueError, "Inserted article numbers"):
            evaluate(Path("data"), ndl, legacy, truncated, offline=True)

    def test_reject_stale_display_projection_and_unrelated_date_witness(self):
        ndl = read(EVIDENCE / "historical-ndl-index-gaps.json")
        legacy = read(EVIDENCE / "legacy-citation-comparison.json")
        modified = deepcopy(legacy)
        row = next(r for r in modified["comparisons"] if r["law"] == "140AC0000000045"
                   and r["citation"]["address"] == ["2", "", ""])
        selected = next(c for c in row["observations"] if c["source"]["timestamp"] == row["selected"]["before"])
        selected["projection"]["printed_uncommenced"] = []
        with self.assertRaisesRegex(ValueError, "pinned comparison"):
            evaluate(Path("data"), ndl, modified, read(REVIEW), offline=True)
        unrelated = read(REVIEW)
        date = unrelated["amendments"][3]["date"]
        unrelated["amendments"][2]["date"].update(xml=date["xml"], path=date["path"])
        with self.assertRaisesRegex(ValueError, "not tied to the target act"):
            evaluate(Path("data"), ndl, legacy, unrelated, offline=True)
