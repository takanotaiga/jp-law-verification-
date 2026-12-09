from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import unittest
from xml.etree import ElementTree
from zipfile import ZipFile

from jplaw.appendix_row_references import APPENDIX_REPORT, EVIDENCE, ROWS, project_xml, review, row_reference
from jplaw.counted_reference_index import source_bytes
from jplaw.source import json_bytes


DATA = Path("data")
DB = DATA / "law.db"
RAW_AVAILABLE = DB.exists() and (DATA / "bulk.zip").exists()


class AppendixRowReferenceTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(EVIDENCE.read_bytes())

    def test_complete_review_distinguishes_rows_headers_and_nested_cell_scope(self):
        self.assertEqual(len(self.report["references"]), 69)
        self.assertEqual(self.report["source_revisions"], 18)
        self.assertEqual(self.report["target_revisions"], 18)
        self.assertEqual(self.report["status_counts"], {"printed-row-match": 63,
                                                        "printed-row-match-cited-column-unverified": 1,
                                                        "row-group-label-present-cell-reference-unverified": 5})
        external, = [row for row in self.report["references"] if row["basis"] == "named-law-as-of-inventory"]
        self.assertEqual(external["row"]["printed_number"], "一")
        self.assertEqual(external["row"]["physical_row"], 2)
        self.assertIn("の第三欄又は第四欄", external["following_characters"])
        for row in self.report["references"]:
            if "group" in row:
                self.assertFalse(row["target_paths"])
                self.assertGreater(row["group"]["physical_row"], int(row["number"][0]))

    @unittest.skipUnless(RAW_AVAILABLE, "requires the official archive and index")
    def test_injected_numbered_appendix_never_becomes_the_cited_row(self):
        revision = "428M60000008055_20170316_429M60000008010"
        ref = next(r for r in self.report["references"] if r["revision"] == revision and r["row_quote"] == "別表一の項")
        with sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True) as db, ZipFile(DATA / "bulk.zip") as archive:
            raw, _ = source_bytes(DATA, archive, db, revision)

        def classify(raw):
            law_number, nodes, sentences, table = project_xml(raw, include_table=True)
            return row_reference(ref, sentences[ref["path"]], nodes, law_number, table)

        original = classify(raw)
        self.assertEqual(original["status"], "printed-row-match")
        self.assertTrue(original["target_paths"][0].endswith("/TableRow[1]"))
        document = ElementTree.fromstring(raw)
        body = document.find(".//LawBody")
        unnumbered = body.find("AppdxTable")
        standalone = deepcopy(unnumbered)
        standalone.set("Num", "1")
        standalone.find("AppdxTableTitle").text = "別表第一"
        body.append(standalone)
        combined = classify(ElementTree.tostring(document, encoding="utf-8"))
        self.assertEqual(combined, original)

        body.remove(unnumbered)
        numbered_only = classify(ElementTree.tostring(document, encoding="utf-8"))
        self.assertEqual(numbered_only["status"], "unnumbered-main-table-unverified")
        self.assertEqual(numbered_only["target_paths"], [])

        body.remove(standalone)
        first_cell = unnumbered.find("TableStruct/Table/TableRow/TableColumn/Sentence")
        first_cell.text = "二"
        body.append(unnumbered)
        duplicate = classify(ElementTree.tostring(document, encoding="utf-8"))
        self.assertEqual(duplicate["status"], "unnumbered-table-row-labels-unverified")
        self.assertEqual(duplicate["target_paths"], [])

    @unittest.skipUnless(RAW_AVAILABLE and ROWS.exists(), "requires the pinned appendix receipt and original XML")
    def test_all_source_and_target_rows_replay_byte_for_byte(self):
        with sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True) as db:
            report = review(DATA, db, ROWS, APPENDIX_REPORT.read_bytes())
        self.assertEqual(json_bytes(report), EVIDENCE.read_bytes())
