import json
from pathlib import Path
import unittest
from xml.etree import ElementTree
from zipfile import ZipFile

from jplaw.ir_fee_cell_references import EVIDENCE, REVISION, ROW_REPORT, evaluate, projection
from jplaw.source import json_bytes


DATA = Path("data")
API = DATA / "api" / "ir-fee-cell-case" / f"{REVISION}.xml"


class IntegratedResortFeeCellTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(EVIDENCE.read_bytes())

    def test_five_explicit_group_test_and_fee_columns_match_the_original(self):
        self.assertEqual(self.report["confirmed_cell_references"], 5)
        table = self.report["table"]
        self.assertEqual((table["physical_rows"], table["test_rows"]), (194, 192))
        self.assertEqual(table["row_scope_modes"], {"explicit": 10, "rowspan": 10, "open-border": 172})
        self.assertEqual(table["groups"][7]["test_numbers"], [None])
        references = self.report["references"]
        self.assertEqual([(r["target"]["group"], r["target"]["test_number"], r["target"]["physical_row"])
                          for r in references], [(1, 24, 25), (2, 23, 55), (3, 20, 82), (4, 34, 123), (5, 6, 132)])
        for row in references:
            self.assertEqual(row["target"]["test"]["name"], "カジノ行為に係る試験")
            self.assertEqual(row["target"]["logical_fee_column"], 3)
            self.assertEqual(row["printed_rate"], {"period_hours": 1, "rounding_wording": "までごとに", "yen": 17_200})
            self.assertEqual(row["target"]["group_carry"]["kind"], "open-border")
            self.assertGreater(len(row["target"]["group_carry"]["cell_paths"]), 1)

    @unittest.skipUnless((DATA / "bulk.zip").exists(), "requires the authoritative bulk ZIP")
    def test_cannot_bind_wrong_group_or_duplicate_number_or_broken_border(self):
        rows = [r for r in json.loads(ROW_REPORT.read_bytes())["references"] if r["revision"] == REVISION]
        with ZipFile(DATA / "bulk.zip") as archive:
            raw = archive.read(f"{REVISION}/{REVISION}.xml")

        def document():
            return ElementTree.fromstring(raw)

        def serialized(root):
            return ElementTree.tostring(root, encoding="utf-8")

        target = self.report["references"][0]["target"]
        gapped = document()
        fee_row = gapped.find("." + target["fee"]["path"].removeprefix("/Law[1]").split("/TableColumn[")[0])
        fee_row[0].set("BorderTop", "solid")
        with self.assertRaisesRegex(ValueError, "no verified continuous border"):
            projection(serialized(gapped), rows)

        duplicate = document()
        test_sentence = duplicate.find("." + target["test"]["path"].removeprefix("/Law[1]"))
        test_sentence.text = test_sentence.text.replace("２４", "２３", 1)
        with self.assertRaisesRegex(ValueError, "duplicated, missing or unordered"):
            projection(serialized(duplicate), rows)

        wrong = document()
        source_path = self.report["references"][0]["source"]["category_path"]
        wrong.find("." + source_path.removeprefix("/Law[1]")).text = "電子テーブルゲームシステム"
        with self.assertRaisesRegex(ValueError, "printed group heading do not match"):
            projection(serialized(wrong), rows)

        amount = document()
        fee_sentence = amount.find("." + target["fee"]["path"].removeprefix("/Law[1]"))
        fee_sentence.text = fee_sentence.text.replace("一万七千二百円", "一万七千三百円")
        changed = projection(serialized(amount), rows)
        self.assertEqual(changed["references"][0]["printed_rate"]["yen"], 17_300)
        self.assertEqual(changed["references"][1]["printed_rate"]["yen"], 17_200)

    @unittest.skipUnless((DATA / "bulk.zip").exists() and API.exists(), "requires both retained official XML deliveries")
    def test_api_and_bulk_replay_retained_evidence(self):
        self.assertEqual(json_bytes(evaluate(DATA, ROW_REPORT.read_bytes(), offline=True)), EVIDENCE.read_bytes())
