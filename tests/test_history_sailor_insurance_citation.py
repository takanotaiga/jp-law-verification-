from copy import deepcopy
from datetime import date
from importlib.util import find_spec
import json
from pathlib import Path
import shutil
import unittest

from jplaw.asof_probe import has_asof_archive, read_asof_body
from jplaw.history_sailor_insurance_citation import (
    ADDRESS, AMENDED_TEXT, LITERAL, NAMED, SOURCE, amended_cell, checked_citation, gazette, main_projection, mhlw,
    validate_replacement,
)
from jplaw.history_text import read_history_body


ARCHIVE = Path("evidence/archive")
GAZETTE = ARCHIVE / "official-gazette/20170731g001660090.pdf"
SCAN = Path("data/history-national-first-crossrefs.json")


class SailorInsuranceReferenceTests(unittest.TestCase):
    def test_mhlw_rendered_source_retains_the_erroneous_number(self):
        table, history = mhlw(ARCHIVE)
        self.assertIn("平成十九年政令第三十八号", table["anchor_text"]["e000005386"])
        self.assertIn("平成十九年政令第三百十八号", table["anchor_text"]["e000004189"])
        self.assertIn("平二九厚労令八六", history["anchor_text"]["l000000921"])

    @unittest.skipUnless(find_spec("pymupdf"), "PyMuPDF is required to inspect the official Gazette's amendment marks")
    def test_official_amendment_changes_the_title_and_retains_the_address(self):
        sections = amended_cell(GAZETTE)
        validate_replacement(sections)
        self.assertEqual(sections["amended"]["cell"], AMENDED_TEXT)
        self.assertEqual([len(sections[k]["underlined"]) for k in ("amended", "previous")], [18, 32])
        for field, text in (("cell", "第十七条"), ("underlined", "")):
            altered = deepcopy(sections)
            altered["amended"][field] = text
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "scoped replacement"):
                validate_replacement(altered)
        with self.assertRaisesRegex(ValueError, "scoped replacement"):
            validate_replacement({"previous": sections["amended"], "amended": sections["previous"]})

    @unittest.skipUnless(shutil.which("pdftotext") and find_spec("pymupdf"), "Poppler and PyMuPDF replay the official Gazette")
    def test_promulgation_and_amendment_sources_replay(self):
        report = gazette(ARCHIVE)
        self.assertEqual(report["effective_date"], "2017-08-01")
        self.assertEqual(len(report["pages"]), 8)
        self.assertIn("第百条の表七の項", report["pages"][2]["witness"])

    @unittest.skipUnless(SCAN.is_file(), "Frozen national historical replay requires the original full scan")
    def test_adversarial_changes_to_the_archived_citation_are_rejected(self):
        report = json.loads(SCAN.read_bytes())
        row = next(ref for ref in report["references"] if ref["revision"].startswith(SOURCE + "_")
                   and ref["law_candidates"] == [LITERAL])
        _, raw = read_history_body(Path("data"), row["revision"])
        self.assertFalse(checked_citation(row, raw)["matches_amended_table"])
        for field, value in [("quote", row["quote"].replace("第三十八", "第三百十八")),
                             ("path", row["path"].replace("TableRow[9]", "TableRow[8]")),
                             ("address", [*ADDRESS[:2], "2"]),
                             ("span", [row["span"][0] + 1, row["span"][1]]),
                             ("source_sha256", "0" * 64)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                checked_citation({**row, field: value}, raw)

    @unittest.skipUnless(has_asof_archive(Path("data/api/asof-text") / NAMED / "2017-04-01.xml"),
                         "The named target's official dated response is required")
    def test_named_target_rejects_a_mutated_xml_address(self):
        raw, _, _ = read_asof_body(Path("data"), NAMED, date(2017, 4, 1), offline=True)
        paths, _ = main_projection(raw, NAMED)
        self.assertEqual(len(paths), 1)
        target_marker = b'<Article Num="16_2"'
        self.assertEqual(raw.count(target_marker), 1)
        with self.assertRaises(ValueError):
            main_projection(raw.replace(target_marker, b'<Article Num="900"'), NAMED)
