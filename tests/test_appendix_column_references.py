import json
from pathlib import Path
import unittest
from xml.etree import ElementTree
from zipfile import ZipFile

from jplaw.appendix_column_references import EVIDENCE, ROW_REPORT, evaluate, source_projection, target_projection
from jplaw.source import json_bytes


DATA = Path("data")
CACHE = DATA / "api/appendix-column-case"


class AppendixColumnReferenceTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(EVIDENCE.read_bytes())

    def test_header_is_not_counted_as_a_numbered_row_and_editions_are_distinct(self):
        self.assertEqual(self.report["source"]["printed_address"], ["18", "1"])
        self.assertEqual(self.report["source"]["connector"], "又は")
        self.assertEqual(self.report["source"]["columns"], [3, 4])
        past = self.report["target_at_citing_revision_date"]
        latest = self.report["target_frozen"]
        self.assertEqual(past["cited_row"], latest["cited_row"])
        self.assertEqual(past["cited_row"]["physical_row"], 2)
        self.assertEqual([column["physical_column"] for column in latest["alternative_columns"]], [3, 4])
        self.assertEqual([column["sentence_count"] for column in past["alternative_columns"]], [21, 5])
        self.assertEqual([column["sentence_count"] for column in latest["alternative_columns"]], [29, 5])
        self.assertTrue(all(change["projected_words_or_sentence_structure_changed"]
                            for change in self.report["edition_comparison"]["changes"]))

    @unittest.skipUnless((DATA / "bulk.zip").exists(), "requires the official bulk ZIP")
    def test_real_xml_mutation_rejects_shifted_columns_and_a_different_connector(self):
        parent, = [r for r in json.loads(ROW_REPORT.read_bytes())["references"]
                   if r["status"] == "printed-row-match-cited-column-unverified"]
        with ZipFile(DATA / "bulk.zip") as archive:
            raw_target = archive.read(f"{parent['target_revision']}/{parent['target_revision']}.xml")
            raw_source = archive.read(f"{parent['revision']}/{parent['revision']}.xml")
        source = self.report["source"]
        target = ElementTree.fromstring(raw_target)
        target.find(".//AppdxTable/TableStruct/Table/TableRow[2]/TableColumn[3]").set("colspan", "2")
        with self.assertRaisesRegex(ValueError, "unsupported logical column"):
            target_projection(ElementTree.tostring(target, encoding="utf-8"), parent["target_revision"], source)

        target = ElementTree.fromstring(raw_target)
        headings = target.find(".//AppdxTable/TableStruct/Table/TableRow[1]")
        headings[2][0].text, headings[3][0].text = headings[3][0].text, headings[2][0].text
        with self.assertRaisesRegex(ValueError, "headings differ"):
            target_projection(ElementTree.tostring(target, encoding="utf-8"), parent["target_revision"], source)

        changed_source = ElementTree.fromstring(raw_source)
        sentence = changed_source.find("." + source["path"].removeprefix("/Law[1]"))
        sentence.text = sentence.text.replace("第三欄又は第四欄", "第三欄及び第四欄", 1)
        with self.assertRaisesRegex(ValueError, "selector is not verified"):
            source_projection(ElementTree.tostring(changed_source, encoding="utf-8"), parent["revision"], parent)

    @unittest.skipUnless((DATA / "bulk.zip").exists() and CACHE.exists(), "requires the archived official date responses")
    def test_all_dated_official_editions_replay_byte_for_byte(self):
        self.assertEqual(json_bytes(evaluate(DATA, ROW_REPORT.read_bytes(), offline=True)), EVIDENCE.read_bytes())
