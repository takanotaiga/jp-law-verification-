from collections import Counter
from datetime import date
import json
import os
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from jplaw.asof_probe import read_asof_body
from jplaw.civil_jurisdiction_table_expansion import LAW, article_five, evaluate, source_addresses
from jplaw.source import json_bytes


CENSUS = Path("data/history-source-new-unqualified-census.json")
REPORT = Path("evidence/civil-jurisdiction-table-expansion.json")


class CivilJurisdictionTableExpansionTest(unittest.TestCase):
    def setUp(self):
        self.exact_report = REPORT.read_bytes()
        self.report = json.loads(self.exact_report)

    def test_numbered_table_census_and_second_leaf(self):
        reports = self.report["observations"]
        self.assertEqual(Counter(r["source_article"] for r in reports), {"185": 6, "47": 3})
        self.assertEqual(len(self.report["target_editions"]), 6)
        self.assertEqual(self.report["address_bindings"], 15)
        self.assertEqual(Counter(r["target_receipt"]["selection"] for r in reports),
                         {"as-of-api": 8, "exact-revision-from-history": 1})
        self.assertEqual(Counter(e["article_5"]["layout"] for e in self.report["target_editions"]),
                         {"subitems-in-cell": 5, "subitems-in-rows": 1})
        article_3_3 = [e["article_3_3"] for e in self.report["target_editions"] if "article_3_3" in e]
        self.assertEqual([e["matched_logical_cells"] for e in article_3_3], [26] * 5)
        printed = self.report["publications"]
        layouts = printed["layout_act_article_47"]
        self.assertIn("明治二十三年法律第二十九号）第八条", layouts["original"]["text"])
        self.assertEqual(layouts["citation_amendment"]["directive"][0], "CA00302")
        self.assertIn("「通商産業省の」を「経済産業省の」に", layouts["ministry_amendment"]["directive"])
        for row in reports:
            source = row["reference"]
            self.assertEqual(len(row["citations"]), 2 if row["source_article"] == "185" else 1)
            self.assertEqual(row["legal_applicability"], "unverified")
            for citation in row["citations"]:
                left, right = citation["span"]
                self.assertEqual(row["source_sentence"][left:right], citation["quote"])
                self.assertEqual(citation["target"]["text"][0], "ハ" if len(citation["address"]) == 3 else "四")
            self.assertEqual(source["address"][0], row["citations"][0]["address"][0])
            if row["source_article"] == "185":
                first, second = row["citations"]
                self.assertEqual((first["span"], first["suffix_span"]), ([6, 26], [25, 26]))
                self.assertEqual((second["span"], second["suffix_span"]), ([28, 35], [34, 35]))
                self.assertTrue(first["target"]["path"].endswith("TableRow[10]/TableColumn[1]/Sentence[1]"))
                self.assertTrue(second["target"]["path"].endswith("TableRow[8]/TableColumn[1]/Sentence[4]"))
                companion = row["source_companion_sentence"]["text"]
                self.assertIn("これらの規定中「発起人」とあるのは、「設立企画人」と読み替える", companion)
                self.assertEqual(row["source_sentence"] + companion, printed["reconstructed_investment_article_185"])
            else:
                self.assertEqual(row["source_sentence"], layouts["reconstructed_article_47"])
        for edition in self.report["target_editions"]:
            subitems = edition["article_5"]["item_8_subitems"]
            self.assertEqual([value["label"] for value in subitems], list("イロハニ"))
            self.assertEqual(subitems[2]["text"], subitems[2]["publication_text"])
            self.assertIn("財団からの役員", subitems[1]["text"])
            self.assertIn("財団から役員", subitems[1]["publication_text"])

    def test_wrong_suffix_rejected_even_with_unchanged_parent_census_span(self):
        row = next(r for r in self.report["observations"] if r["source_article"] == "185")
        text, ref = row["source_sentence"], row["reference"]
        for index, diagnostic in ((25, "does not extend"), (34, "lost the coordinated")):
            for replacement in ("ロ", ""):
                altered = text[:index] + replacement + text[index + 1:]
                left, right = ref["span"]
                self.assertEqual(altered[left:right], ref["quote"])
                with self.assertRaisesRegex(ValueError, diagnostic):
                    source_addresses(altered, ref)

    @unittest.skipUnless(os.environ.get("JPLAW_PUBLICATION_INTEGRATION") == "1", "requires pinned House and e-Gov caches")
    def test_replay_raw_editions_and_reject_reordered_current_article_five_subitems(self):
        self.assertEqual(json_bytes(evaluate(Path("data"), CENSUS.read_bytes(), offline=True)), self.exact_report)
        raw, revision, _ = read_asof_body(Path("data"), LAW, date(2021, 2, 15), offline=True)
        xml = ET.fromstring(raw)
        article, = [a for a in xml.find("law_full_text/Law/LawBody/MainProvision").iter("Article") if a.get("Num") == "5"]
        eighth = article.findall("Paragraph/TableStruct/Table/TableRow")[7].find("TableColumn")
        self.assertTrue(eighth[3].text.startswith("ハ　"))
        eighth[2].text, eighth[3].text = eighth[3].text, eighth[2].text
        with self.assertRaisesRegex(ValueError, "subitems must appear"):
            article_five(ET.tostring(xml, encoding="utf-8"), revision, self.report["publications"]["article_5"])


if __name__ == "__main__":
    unittest.main()
