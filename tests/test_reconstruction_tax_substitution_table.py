import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

from jplaw.local_tax_substitution_table import Cell, upper_cell
from jplaw.prove import check
from jplaw.reconstruction_tax_substitution_table import NAMESPACE, align_four_columns, generate, run, selectors
from jplaw.source import digest, json_bytes


REPORT = Path("evidence/reconstruction-tax-substitution-table.json")
CERTIFICATES = Path("evidence/cases/ReconstructionTaxSubstitutionCertificates.lean")
MANIFEST = Path("evidence/reconstruction-tax-substitution-table-certificates.json")
SAMPLE = Path("evidence/citation-sample.json")
LABELS = Path("evidence/citation-labels.json")


class ReconstructionTaxSubstitutionTests(unittest.TestCase):
    def test_omitted_item_and_paragraph_prefixes_are_distinct_spans(self):
        text = "第四十条の三の三第二十二項第一号及び第二号、第二十三項並びに第二十五項"
        parsed = selectors(text)
        self.assertEqual([p["item"] for p in parsed], ["1", "2", "", ""])
        self.assertEqual([p["paragraph"] for p in parsed], ["22", "22", "23", "25"])
        self.assertEqual([text[slice(*p["span"])] for p in parsed], [p["quote"] for p in parsed])
        projected = selectors("第四十条の三の三第二十二項各号、第二十三項及び第二十五項")
        self.assertEqual(projected[0]["item"], "each-item")
        for ambiguous in ("第四十条の三の三第二十二項及び第二号", "第四十条の三の三第二十二項第一号から第二号まで"):
            with self.subTest(ambiguous=ambiguous), self.assertRaises(ValueError):
                selectors(ambiguous)

    def test_invalid_geometry_and_closed_border_are_rejected(self):
        table_xml = "<Table><TableRow>" + "".join(f"<TableColumn><Sentence>{h}</Sentence></TableColumn>"
                    for h in ("第一欄", "第二欄", "第三欄", "第四欄")) + "</TableRow></Table>"
        cells = [f"/Table/TableRow[1]/TableColumn[{i}]/Sentence[1]" for i in range(1, 5)]
        nodes = {path: ("Sentence", "", 0, 0, 0) for path in cells}
        readings = dict(zip(cells, ("第一欄", "第二欄", "第三欄", "第四欄")))
        _, physical, rows = align_four_columns(ET.fromstring(table_xml), "/Table", nodes, readings)
        self.assertEqual((len(physical), rows), (4, 1))
        with self.assertRaisesRegex(ValueError, "overlaps or exceeds four columns"):
            mutated = table_xml.replace("<TableColumn>", '<TableColumn colspan="2">', 1)
            align_four_columns(ET.fromstring(mutated), "/Table", nodes, readings)
        with self.assertRaisesRegex(ValueError, "no verified continuous border"):
            upper_cell({(1, 1): Cell("head", "租税特別措置法", {"BorderBottom": "solid"}),
                        (2, 1): Cell("below", "", {"BorderTop": "none"})}, 2)

    def test_certificates_bind_real_scope_and_reject_a_closed_border(self):
        report = json.loads(REPORT.read_bytes())
        self.assertEqual(len(report["target_editions"]), 12)
        self.assertEqual([e["table_rows_with_header"] for e in report["source_editions"]], [221, 154, 154])
        self.assertEqual([e["article_40_3_3_rows"][0]["row"] for e in report["source_editions"]], [73, 57, 57])
        self.assertEqual(report["official_wording_change"]["effective_date_for_this_text_change"], "2027-01-01")
        self.assertIsNone(report["source_editions"][2]["api"]["enforcement_date"])
        lean, bindings = generate(report)
        self.assertEqual(CERTIFICATES.read_bytes(), lean)
        self.assertEqual(json.loads(MANIFEST.read_bytes())["report_sha256"], digest(REPORT))
        valid, output = check(CERTIFICATES, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        with TemporaryDirectory() as directory:
            report["source_editions"][0]["article_40_3_3_rows"][0]["border_chain"][2]["attributes"]["BorderTop"] = "solid"
            mutant, mutant_bindings = generate(report)
            path = Path(directory) / "Mutation.lean"
            path.write_bytes(mutant)
            valid, output = check(path, mutant_bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid, output)

    @unittest.skipUnless(os.environ.get("JPLAW_CORPUS_INTEGRATION") == "1", "requires official full editions and primary text")
    def test_full_raw_scope_and_publication_replay(self):
        with sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db:
            observed = run(Path("data"), db, SAMPLE.read_bytes(), LABELS.read_bytes(), offline=True)
        self.assertEqual(REPORT.read_bytes(), json_bytes(observed))
