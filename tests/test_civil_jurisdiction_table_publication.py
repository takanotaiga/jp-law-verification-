from copy import deepcopy
from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

from jplaw.asof_probe import read_asof_body
from jplaw.civil_jurisdiction_table_publication import LAW, NAMESPACE, evaluate, generate, source_span, xml_projection
from jplaw.prove import check
from jplaw.source import digest, json_bytes


CENSUS = Path("data/history-source-unqualified-census-final.json")
REPORT = Path("evidence/civil-jurisdiction-table-publication.json")
PROOF = Path("evidence/cases/CivilJurisdictionTableCertificates.lean")
MANIFEST = Path("evidence/civil-jurisdiction-table-publication-certificates.json")


class CivilJurisdictionTablePublicationTest(unittest.TestCase):
    def setUp(self):
        self.raw = REPORT.read_bytes()
        self.report = json.loads(self.raw)

    def test_house_act_introduces_both_target_and_full_source_address(self):
        source = self.report["publication"]
        self.assertEqual(source["lead"][0], "CA00022")
        self.assertIn("次の各号", source["lead"][1])
        self.assertEqual([row["item"] for row in source["cells"]], list(range(1, 14)))
        self.assertEqual([row["label"] for row in source["item_7_subitems"]], list("イロハニ"))
        self.assertIn("第百八十五条中", source["investment_act_article_185_edit"][-1][1])
        self.assertIn("第三条の三第七号ハ及び", source["investment_act_article_185_edit"][-1][1])
        editions = self.report["target_editions"]
        refs = self.report["references"]
        self.assertEqual((len(editions), len(refs)), (8, 15))
        self.assertEqual(sum(row["references"] for row in editions), 15)
        for row in editions:
            self.assertEqual((row["logical_rows"], row["physical_rows"], row["matched_logical_cells"]), (13, 17, 26))
            self.assertEqual(row["condition_rowspan"], 5)
            self.assertEqual([item["row"] for item in row["item_7_subitems"]], [8, 9, 10, 11])
        for ref in refs:
            self.assertEqual(ref["leaf_citation"]["span"], [6, 26])
            self.assertEqual(ref["leaf_citation"]["suffix_span"], [25, 26])
            self.assertEqual(ref["leaf_citation"]["suffix"], "ハ")
            self.assertIn("/TableRow[10]/", ref["leaf_path"])
            self.assertEqual(ref["leaf_text"], source["item_7_subitems"][2]["printed"])
            self.assertEqual(ref["legal_applicability"], "unverified")

    def test_parent_item_resolution_does_not_allow_wrong_leaf_or_missing_order(self):
        ref = self.report["references"][0]
        for replacement in ("ロ", ""):
            altered = ref["source_sentence"][:25] + replacement + ref["source_sentence"][26:]
            self.assertEqual(altered[6:25], ref["reference"]["quote"])
            with self.assertRaisesRegex(ValueError, "does not extend"):
                source_span(altered, ref["reference"])
        verified, ids = generate(self.report, sha256(self.raw).hexdigest())
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(verified, PROOF.read_bytes())
        self.assertEqual(manifest["bindings"], ids)
        self.assertEqual(manifest["report_sha256"], digest(REPORT))
        self.assertEqual(manifest["lean_sha256"], digest(PROOF))
        valid, diagnostic = check(PROOF, ids, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, diagnostic)
        missing, reordered, wrong = (deepcopy(self.report) for _ in range(3))
        missing["target_editions"][0]["item_7_subitems"].pop(2)
        reordered["target_editions"][0]["item_7_subitems"][2:] = list(
            reversed(reordered["target_editions"][0]["item_7_subitems"][2:]))
        wrong["references"][0]["leaf_citation"]["quote"] = ref["leaf_citation"]["quote"][:-1] + "ロ"
        with TemporaryDirectory() as directory:
            proof = Path(directory) / "IncorrectLeaf.lean"
            for mutation in (missing, reordered, wrong):
                package, ids = generate(mutation, sha256(json_bytes(mutation)).hexdigest())
                proof.write_bytes(package)
                valid, diagnostic = check(proof, ids, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid, diagnostic)
                self.assertIn("rfl", diagnostic)

    @unittest.skipUnless(os.environ.get("JPLAW_PUBLICATION_INTEGRATION") == "1", "requires pinned House and e-Gov caches")
    def test_original_and_all_sources_replay_and_raw_duplicate_leaf_fails(self):
        replayed = evaluate(Path("data"), CENSUS.read_bytes(), offline=True)
        self.assertEqual(json_bytes(replayed), self.raw)
        raw, revision, _ = read_asof_body(Path("data"), LAW, date(2017, 6, 2), offline=True)
        leaf = self.report["publication"]["item_7_subitems"][2]["printed"]
        xml = ET.fromstring(raw)
        article, = [node for node in xml.find("law_full_text/Law/LawBody/MainProvision").iter("Article")
                    if node.get("Num") == "3_3"]
        target = article.findall("Paragraph/TableStruct/Table/TableRow")[9].find("TableColumn/Sentence")
        self.assertEqual(target.text, leaf)
        target.text = "ロ" + leaf[1:]
        altered = ET.tostring(xml, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "subitems must appear"):
            xml_projection(altered, revision, self.report["publication"])


if __name__ == "__main__":
    unittest.main()
