from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from jplaw.audit import independent
from jplaw.cite import Titles
from jplaw.history_text import read_history_body
from jplaw.history_title_number_screen import (
    RULE, classify, joint_order_style, linked_address, number_key, printed_pairs, title_context,
)


DATA = Path("data")
REPORT = Path("evidence/history-title-number-screen.json")


class HistoryTitleNumberScreenTests(unittest.TestCase):
    def test_longest_title_preserves_raw_unicode_boundaries_and_matched_parentheses(self):
        text = "😀説明用施行令（平成十九年政令第三十八号）第五条、別の施行令(平成19年政令第38号)、不明令（平成十九年政令第三十八号)"
        titles = Titles(("説明用施行令", "施行令", "別の施行令"))
        first, second = printed_pairs(text, titles)
        self.assertEqual(first["title_span"], [1, 7])
        for row in (first, second):
            for name, span in (("title", "title_span"), ("number", "number_span"), ("quote", "span")):
                lo, hi = row[span]
                self.assertEqual(row[name], text[lo:hi])
        self.assertEqual(number_key(first["number"]), number_key(second["number"]))
        self.assertEqual(number_key("平成元年政令第３８号"), number_key("平成一年政令第三十八号"))

    def test_exact_spelling_precedes_explicit_variant_and_unknown_is_separate(self):
        numbers = {number_key("平成十九年政令第三十八号"): {"B"}}
        exact = {"仮の法律施行令": {"A"}, "別の法施行令": {"B"}}
        variant = {"仮の法施行令": {"A"}, "別の法施行令": {"C"}}
        entities = {key: {"law_num": "平成十九年政令第三十八号"} for key in "ABC"}
        for title, expected in (
            ("仮の法施行令", (RULE, "different-archived-law-identities", ["A"], ["B"], [])),
            ("別の法施行令", ("exact-title", "concordant", ["B"], ["B"], ["C"])),
            ("未収録名", ("title-unrecognized", "title-unrecognized", [], ["B"], [])),
        ):
            pair = {"title": title, "number": "平成十九年政令第三十八号"}
            self.assertEqual(classify(pair, numbers, exact, variant, entities), expected)
        missing = {"title": "仮の法律施行令", "number": "平成十九年政令第三百十八号"}
        self.assertEqual(classify(missing, numbers, exact, variant, entities)[1],
                         "printed-number-unavailable-in-archived-inventory")
        ambiguous = {"仮の法律施行令": {"A", "C"}}
        self.assertEqual(classify(missing, numbers, ambiguous, variant, entities)[1], "authority-ambiguous")
        pair = {"title": "仮の法律施行令", "number": "平成十九年政令第三十八号"}
        self.assertEqual(classify(pair, numbers, {"仮の法律施行令": {"A", "B"}}, variant, entities)[1],
                         "concordant-after-number-disambiguation")

    def test_suffix_inside_longer_name_and_joint_order_number_styles_have_separate_guards(self):
        self.assertEqual(title_context("旧国民"), "title-boundary-unverified")
        self.assertEqual(title_context("の規定による廃止前の"), "explicit-historical-title-context")
        self.assertEqual(title_context("前節に規定する"), "explicit-title-boundary")
        self.assertEqual(joint_order_style("令和四年デジタル庁令・総務省令第一号", "令和四年デジタル庁・総務省令第一号"),
                         {"printed_office": "デジタル庁令・", "archived_office": "デジタル庁・"})
        self.assertIsNone(joint_order_style("令和四年デジタル庁令・総務省令第一号", "令和四年デジタル庁・総務省令第二号"))

    def test_number_side_address_must_describe_the_same_number_and_preserves_inventory_disagreement(self):
        pair = {"quote": "仮の法施行令（平成十九年政令第三十八号）", "number": "平成十九年政令第三十八号"}
        record = {"quote": "平成十九年政令第三十八号）第五条", "span": [20, 36], "asof": "2017-01-01",
                  "address": ["5", "", ""], "law_candidates": ["B"], "status": "edition-candidates",
                  "targets": [{"status": "address-present"}]}
        self.assertTrue(linked_address(record, pair, ["B"])["candidate_inventory_agrees"])
        self.assertFalse(linked_address(record, pair, ["C"])["candidate_inventory_agrees"])
        method, state, _, literal, _ = classify(
            pair | {"title": "仮の法施行令"}, {number_key(pair["number"]): {"B"}},
            {}, {"仮の法施行令": {"A"}}, {"A": {"law_num": "平成十九年政令第三百十八号"}},
        )
        self.assertEqual((method, state), (RULE, "different-archived-law-identities"))
        self.assertEqual(linked_address(record, pair, literal)["targets"][0]["status"], "address-present")
        with self.assertRaisesRegex(ValueError, "different printed text"):
            linked_address(record | {"quote": "平成十九年政令第三百十八号）第五条"}, pair, ["B"])

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires archived official edition XML")
    def test_retained_ship_and_article_100_source_spans_replay_from_xml(self):
        report = json.loads(REPORT.read_bytes())
        ship = [row for row in report["ship_control"]["candidates"]
                if row["title"] == "船舶救命設備規則" and row["source_article"] == "41"]
        article = [row for row in report["national_cohorts"]["national-first"]["candidates"]
                   if row["source_revision"].startswith("315M10000100005_")
                   and row["source_article"] == "100" and row["number"] == "平成十九年政令第三十八号"]
        self.assertEqual(len(ship), 4)
        self.assertGreater(len(article), 0)
        self.assertEqual({row["matcher"] for row in ship}, {"exact-title"})
        self.assertEqual({row["matcher"] for row in article}, {RULE})
        for row in ship + article[:3]:
            _, raw = read_history_body(DATA, row["source_revision"])
            self.assertEqual(sha256(raw).hexdigest(), row["source_sha256"])
            _, _, sentences = independent(raw)
            text = sentences[row["source_xml_path"]]
            lo, hi = row["span"]
            self.assertEqual(text[lo:hi], row["quote"])

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires archived official queries and XML")
    def test_independent_ndl_and_dated_xml_evidence_replays(self):
        subprocess.run([sys.executable, "-m", "jplaw.history_title_number_review", "--verify"],
                       check=True, capture_output=True)


if __name__ == "__main__":
    unittest.main()
