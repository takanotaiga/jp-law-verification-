import json
from pathlib import Path
import unittest
from xml.etree import ElementTree

from jplaw.history_second_spread_empty_main import (
    BASELINE, EVIDENCE, RESPONSES, evaluate, ordered_comparison, physical_shape,
)
from jplaw.history_source_absence_audit import projection
from jplaw.source import json_bytes


DATA = Path("data")
CACHE = DATA / "api/national-second-empty"


class SecondSpreadEmptyMainTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(EVIDENCE.read_bytes())

    def test_every_original_pair_and_newly_observed_companion_is_preserved(self):
        self.assertEqual(self.report["reviewed_original_empty_pairs"], 118)
        self.assertEqual(self.report["reviewed_source_sites"], 28)
        self.assertEqual(self.report["initial_empty_editions"], 12)
        self.assertEqual(self.report["verified_empty_editions_with_new_exact_bodies"], 13)
        self.assertEqual(self.report["previously_unavailable_pairs_now_observed"],
                         {"address-present": 7, "main-provision-unavailable": 2})
        self.assertEqual(sorted(self.report["dispositions_by_original_empty_pair"].values()), [7, 111])
        self.assertEqual(sorted(self.report["dispositions_by_source_site"].values()), [7, 21])
        self.assertEqual(len(self.report["pre_floor_date_rejections"]), 6)
        self.assertEqual(len(self.report["representation_comparisons"]), 10)
        self.assertEqual(self.report["positive_legal_defects"], 0)

    @unittest.skipUnless(BASELINE.exists() and CACHE.exists(), "requires the pinned baseline and official responses")
    def test_offline_replays_the_full_retained_report(self):
        result = evaluate(DATA, BASELINE.read_bytes(), RESPONSES.read_bytes())
        self.assertEqual(json_bytes(result), EVIDENCE.read_bytes())

    @unittest.skipUnless(CACHE.exists(), "requires the official exact candidate responses")
    def test_mutation_cannot_turn_a_supplement_body_empty_or_reorder_a_legal_tree(self):
        empty_revision = "327CO0000000445_20160401_427CO0000000440"
        raw = (CACHE / f"{empty_revision}.xml").read_bytes()
        root = ElementTree.fromstring(raw)
        supplement = root.find(".//LawBody/SupplProvision")
        paragraph = ElementTree.SubElement(supplement, "Paragraph", Num="1")
        sentence = ElementTree.SubElement(paragraph, "Sentence")
        sentence.text = "附則本文"
        mutated = ElementTree.tostring(root, encoding="utf-8")
        metadata, nodes, texts = projection(mutated, empty_revision)
        with self.assertRaisesRegex(ValueError, "Unverified nonempty"):
            physical_shape(mutated, empty_revision, metadata, (nodes, texts))

        revision = "336AC0000000234_20160401_426AC0000000072"
        raw = (CACHE / f"{revision}.xml").read_bytes()
        body = json.loads((CACHE / f"{revision}.json").read_bytes())
        body["law_full_text"]["children"].reverse()
        with self.assertRaisesRegex(ValueError, "differ outside whitespace-only"):
            ordered_comparison(raw, body, revision)
