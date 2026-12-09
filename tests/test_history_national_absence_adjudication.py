import json
from pathlib import Path
import unittest
from xml.etree import ElementTree

from jplaw.audit import independent
from jplaw.history_national_absence_adjudication import (
    BASELINE, COMPANY_CASE, COMP_ALT, COMPENSATION, COMMERCE, EDUCATION, EDUCATION_ATTEMPTS, EVIDENCE, TAX,
    EDUCATION_SELECTED, education_tree_match, evaluate, supplement_witness,
)
from jplaw.history_text import read_history_body
from jplaw.source import json_bytes


DATA = Path("data")


class HistoricalNationalAbsenceTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(EVIDENCE.read_bytes())

    def test_six_pairs_have_distinct_source_bound_dispositions(self):
        cases = {case["target_law"]: case for case in self.report["cases"]}
        self.assertEqual({law: len(case["observed_absence"]) for law, case in cases.items()},
                         {TAX: 1, COMMERCE: 1, EDUCATION: 1, COMPENSATION: 3})
        self.assertEqual(self.report["positive_legal_defects"], 0)
        education = cases[EDUCATION]
        self.assertIn("confirmed-in-date-selected-xml-and-json", education["disposition"])
        self.assertEqual(education["pre_renumbering_item"]["address"], ["11", "1", "6"])
        self.assertEqual(education["later_bulk_item"]["witness"]["address"], ["11", "1", "8"])
        selected = education["date_selected_target"]
        self.assertEqual(selected["revision"], EDUCATION_SELECTED)
        self.assertEqual(selected["target_witness"]["address"], ["11", "1", "8"])
        self.assertEqual(selected["ordered_tree_comparison"]["json_whitespace_only_nodes"], 2)
        self.assertEqual(len(selected["responses"]), 6)
        self.assertEqual(len(education["date_query_diagnostics"]), 2)
        comp = cases[COMPENSATION]
        self.assertEqual(comp["date_selected"]["revision"], COMP_ALT)
        self.assertEqual(len({row["text"] for row in comp["supplementary_witnesses"]}), 1)
        self.assertTrue(all("/SupplProvision[1]/" in row["path"] for row in comp["supplementary_witnesses"]))
        for case in cases.values():
            start, stop = case["citation"]["span"]
            self.assertEqual(case["citation"]["source_text"][start:stop], case["citation"]["quote"])

    @unittest.skipUnless(BASELINE.exists(), "requires the pinned national-spread scan and source archive")
    def test_offline_replays_all_four_primary_source_cases(self):
        report = evaluate(DATA, BASELINE.read_bytes(), EDUCATION_ATTEMPTS.read_bytes(),
                          json.loads(COMPANY_CASE.read_bytes()))
        self.assertEqual(json_bytes(report), EVIDENCE.read_bytes())

    def test_original_supplement_does_not_bind_later_amending_appendix(self):
        body = read_history_body(DATA, COMP_ALT)
        if body is None:
            self.skipTest("requires archived official compensation XML")
        raw = body[1]
        _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
        self.assertIn("/SupplProvision[1]/", supplement_witness(raw, COMP_ALT, (nodes, sentences))["path"])
        tree = ElementTree.fromstring(raw)
        tree.find(".//LawBody/SupplProvision").set("AmendLawNum", "平成二十七年法律第十七号")
        mutation = ElementTree.tostring(tree, encoding="utf-8")
        _, nodes, sentences = independent(mutation, extra_kinds={"Sentence"})
        with self.assertRaisesRegex(ValueError, "No unique supplementary benefit provision"):
            supplement_witness(mutation, COMP_ALT, (nodes, sentences))

    def test_education_format_comparison_rejects_changed_order_or_nonblank_value(self):
        cache = DATA / "api/national-first-spread-absence"
        archive = cache / "education-asof-raw"
        if not archive.exists():
            self.skipTest("requires the date-selected education JSON and exact XML")
        exact = (cache / "education-exact-xml-raw").read_bytes()
        body = json.loads(archive.read_bytes())
        self.assertEqual(education_tree_match(body, exact)["json_whitespace_only_nodes"], 2)

        def labels(node, tag, **attrs):
            return next(step for step in node["children"] if isinstance(step, dict) and step["tag"] == tag
                        and all(step["attr"].get(key) == value for key, value in attrs.items()))

        law = labels(body["law_full_text"], "LawBody")
        main = labels(law, "MainProvision")
        paragraph = labels(labels(main, "Article", Num="11"), "Paragraph", Num="1")
        eighth = labels(paragraph, "Item", Num="8")
        eighth["attr"]["Num"] = "6"
        with self.assertRaisesRegex(ValueError, "ordered legal trees differ"):
            education_tree_match(body, exact)
        eighth["attr"]["Num"] = "8"
        paragraph["children"].reverse()
        with self.assertRaisesRegex(ValueError, "ordered legal trees differ"):
            education_tree_match(body, exact)
