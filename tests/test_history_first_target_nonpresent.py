import json
from pathlib import Path
import unittest
from xml.etree import ElementTree

from jplaw.history_first_target_nonpresent import (
    BASELINE, CURRENT, EVIDENCE, MARINE, NEW_PRINT, OLD_PRINT, RESPONSES, check_receipt,
    evaluate, maritime, observed, source_item,
)
from jplaw.source import json_bytes


DATA = Path("data")
CACHE = DATA / "api/national-first-target-priority-review"


class FirstTargetNonpresentTests(unittest.TestCase):
    def setUp(self):
        self.result = json.loads(EVIDENCE.read_bytes())

    def test_the_six_new_pairs_distinguish_empty_xml_and_a_renumbered_exception(self):
        self.assertEqual(self.result["reviewed_citation_sites"], 6)
        self.assertEqual(self.result["reviewed_pairs"], {"address-absent": 1, "main-provision-unavailable": 5})
        pay = self.result["insurance_payroll"]
        self.assertEqual(pay["empty_exact"]["shape"]["status"], "empty-main-and-supplement-xml")
        self.assertEqual(pay["target_witness"]["address"], ["17_3", "1", ""])
        self.assertEqual(len(pay["source_occurrences"]), 5)
        maritime_case = self.result["maritime_proviso"]
        self.assertEqual([r["source_item"]["cited_number"] for r in maritime_case["source_dated_series"]],
                         [OLD_PRINT, NEW_PRINT, NEW_PRINT])
        self.assertEqual([r["witness"]["address"][0] for r in maritime_case["target_dated_series"]],
                         ["12_2_44", "12_2_43", "12_2_43", "12_2_43"])
        self.assertEqual(maritime_case["normalized_article_fields"], ["Article/@Num", "ArticleTitle"])
        self.assertEqual(self.result["positive_legal_defects"], 0)

    @unittest.skipUnless(BASELINE.exists() and CACHE.exists(), "requires the fixed refresh and downloaded official responses")
    def test_offline_replays_all_original_xml_and_json_evidence(self):
        raw = evaluate(DATA, BASELINE.read_bytes(), RESPONSES.read_bytes())
        self.assertEqual(json_bytes(raw), EVIDENCE.read_bytes())

    @unittest.skipUnless(BASELINE.exists() and CACHE.exists(), "requires original date-selected XML")
    def test_mutation_cannot_force_a_changed_proviso_to_match(self):
        baseline = json.loads(BASELINE.read_bytes())
        ref, = [r for r in baseline["references"] if r["law_candidates"] == [MARINE]]
        snapshots = observed(DATA, check_receipt(RESPONSES.read_bytes()), offline=True)
        raw, receipt = snapshots[MARINE, CURRENT]
        root = ElementTree.fromstring(raw)
        article = root.find(".//MainProvision//Article[@Num='12_2_43']")
        proviso = article.findall("Paragraph/ParagraphSentence/Sentence")[1]
        self.assertTrue(proviso.text.startswith("ただし、"))
        proviso.text = proviso.text.replace("この限りでない", "この限りとする")
        snapshots[MARINE, CURRENT] = ElementTree.tostring(root, encoding="utf-8"), receipt
        with self.assertRaisesRegex(ValueError, "differs beyond its number"):
            maritime(DATA, ref, snapshots)

    @unittest.skipUnless(CACHE.exists(), "requires the dated citing-source XML")
    def test_mutation_of_the_source_scope_from_proviso_to_body_is_rejected(self):
        source = self.result["maritime_proviso"]["source_dated_series"][1]
        receipt = source["selection"]["xml"]
        root = ElementTree.fromstring((CACHE / receipt["key"]).read_bytes())
        locator = source["source_item"]["path"].removeprefix("/Law[1]")
        sentence = root.find(".//Law" + locator)
        sentence.text = sentence.text.replace("ただし書の場合を除く。", "本文の場合を除く。")
        with self.assertRaisesRegex(ValueError, "complete maritime waste reporting exclusion"):
            source_item(ElementTree.tostring(root, encoding="utf-8"), receipt["revision"])
