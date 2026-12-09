from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

from jplaw.local_tax_substitution_table import NAMESPACE, PRESENT, align, evaluate, generate, upper_cell
from jplaw.prove import check
from jplaw.source import digest, json_bytes


SUPPLEMENT = Path("evidence/counted-supplement.json")
SOURCE_ROWS = Path("data/counted-supplement.jsonl")
REPORT = Path("evidence/local-tax-substitution-table.json")
LEAN = Path("evidence/cases/LocalTaxSubstitutionTableCertificates.lean")
MANIFEST = Path("evidence/local-tax-substitution-table-certificates.json")


class LocalTaxSubstitutionTableTest(unittest.TestCase):
    def test_rowspan_places_the_middle_cell_in_its_documented_column(self):
        table = ET.fromstring(
            '<Table><TableRow><TableColumn rowspan="2"><Sentence>規定</Sentence></TableColumn>'
            '<TableColumn><Sentence>引用一</Sentence></TableColumn><TableColumn><Sentence>置換一</Sentence></TableColumn>'
            '</TableRow><TableRow><TableColumn><Sentence>引用二</Sentence></TableColumn>'
            '<TableColumn><Sentence>置換二</Sentence></TableColumn></TableRow></Table>'
        )
        sentences = {f"table/TableRow[{r}]/TableColumn[{c}]/Sentence[1]": text
                     for r, entries in enumerate((("規定", "引用一", "置換一"), ("引用二", "置換二")), 1)
                     for c, text in enumerate(entries, 1)}
        grid = align(table, "table", sentences)
        self.assertEqual(grid[2, 1], grid[1, 1])
        self.assertEqual(grid[2, 2].text, "引用二")
        self.assertEqual(grid[2, 2].path, "table/TableRow[2]/TableColumn[1]")
        self.assertEqual(grid[2, 3].text, "置換二")

    def test_a_blank_cell_cannot_borrow_an_upper_heading_across_a_closed_border(self):
        table = ET.fromstring(
            '<Table><TableRow><TableColumn BorderBottom="none"><Sentence>規定</Sentence></TableColumn>'
            '<TableColumn><Sentence>引用一</Sentence></TableColumn><TableColumn><Sentence>置換一</Sentence></TableColumn>'
            '</TableRow><TableRow><TableColumn BorderTop="none"><Sentence /></TableColumn>'
            '<TableColumn><Sentence>引用二</Sentence></TableColumn><TableColumn><Sentence>置換二</Sentence></TableColumn>'
            '</TableRow></Table>'
        )
        sentences = {f"table/TableRow[{r}]/TableColumn[{c}]/Sentence[1]": text
                     for r, entries in enumerate((("規定", "引用一", "置換一"), ("", "引用二", "置換二")), 1)
                     for c, text in enumerate(entries, 1)}
        heading, chain = upper_cell(align(table, "table", sentences), 2)
        self.assertEqual(heading.text, "規定")
        self.assertEqual(len(chain), 2)
        table.find("./TableRow[1]/TableColumn[1]").set("BorderBottom", "solid")
        with self.assertRaisesRegex(ValueError, "no verified continuous border"):
            upper_cell(align(table, "table", sentences), 2)

    def test_the_pinned_audit_distinguishes_the_literal_quotation_and_replacement(self):
        report = json.loads(REPORT.read_bytes())
        self.assertEqual(report["references"], 156)
        self.assertEqual(report["revisions"], 26)
        self.assertEqual(report["supplement_report_sha256"], digest(SUPPLEMENT))
        self.assertEqual(report["status_counts"], {PRESENT: 156})
        self.assertEqual(report["scope_evidence_counts"], {"explicit-upper-cell": 104, "open-border-continuation": 52})
        self.assertEqual(report["target_occurrences_by_exact_match_count"], {"1": 364})
        case = next(r for r in report["examples_by_source_path"].values()
                    if r["owner_printed_address"] == ["17_2", "5"] and len(r["target_paragraphs"]) == 5)
        self.assertEqual(case["quoted_wording"], "前二条")
        self.assertEqual(case["replacement"]["text"], "附則第十七条の二第一項又は第二項")
        self.assertEqual([(p["article"], p["paragraph"]) for p in case["target_paragraphs"]],
                         [("349_3", n) for n in ("18", "22", "25", "30", "33")])
        self.assertEqual(case["legal_applicability"], "unverified")

    def test_lean_rechecks_exact_source_spans_and_rejects_one_shifted_character(self):
        report = json.loads(REPORT.read_bytes())
        source, bindings = generate(report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(LEAN.read_bytes(), source)
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(manifest["lean_sha256"], sha256(source).hexdigest())
        valid, output = check(LEAN, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        mutant = deepcopy(report)
        mutant["text_witnesses"][0][1] += 1
        source, bindings = generate(mutant)
        with TemporaryDirectory() as scratch:
            proof = Path(scratch) / "Mutation.lean"
            proof.write_bytes(source)
            valid, output = check(proof, bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid, output)

    @unittest.skipUnless(os.environ.get("JPLAW_LOCAL_TAX_INTEGRATION") == "1", "requires the pinned archive")
    def test_exact_quotes_replay_from_all_raw_xml_editions(self):
        receipt = BytesIO()
        with (sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db, SOURCE_ROWS.open("rb") as rows):
            observed = evaluate(Path("data"), db, SUPPLEMENT.read_bytes(), rows, receipt)
        self.assertEqual(json_bytes(observed), REPORT.read_bytes())
        self.assertEqual(sha256(receipt.getvalue()).hexdigest(), observed["publication_receipt_sha256"])
        self.assertEqual(len(receipt.getvalue().splitlines()), observed["references"])
