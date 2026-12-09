from io import BytesIO
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from jplaw.analyze import Analyzer
from jplaw.cite import Titles, citations
from jplaw.counted_reference_index import evaluate
from jplaw.counted_reference_proof import NAMESPACE, shard_source, witness
from jplaw.index import database, parse
from jplaw.prove import check
from jplaw.source import json_bytes


REVISION = "405M50000400070_20260324_508M60000400018"
ASOF = "2026-12-08"
ROOT = "/Law[1]/LawBody[1]/MainProvision[1]"
PARAGRAPH = ROOT + "/Article[1]/Paragraph"


def xml_paragraph(number, *sentences, deleted=False):
    contents = "".join(f"<Sentence>{sentence}</Sentence>" for sentence in sentences)
    flag = ' Delete="true"' if deleted else ""
    return f'<Paragraph Num="{number}"{flag}><ParagraphSentence>{contents}</ParagraphSentence></Paragraph>'


def analyzer_for(content, area="MainProvision"):
    raw = (f"<Law><LawBody><{area}>" + content + f"</{area}></LawBody></Law>").encode()
    header, nodes, sentences = parse(raw, REVISION, "bulk", "fixture.xml", {})
    db = database(":memory:")
    db.execute("INSERT INTO revision VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", header)
    db.executemany("INSERT INTO node VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", nodes)
    db.executemany("INSERT INTO sentence VALUES (?,?,?,?,?,?,?,?,?,?)", sentences)
    return db, Analyzer(db, ASOF)


class CountedReferenceTests(unittest.TestCase):
    def test_external_citations_in_balanced_explanatory_parentheses_do_not_leak(self):
        enclosed = "市町村（地方自治法第一条に規定するものに限る。以下この条において同じ。）について"
        labels = Titles(("地方自治法",))
        recovered = list(citations(enclosed + "前二項を適用する。", labels))[-1]
        self.assertEqual(recovered.kind, "counted-relative")
        self.assertTrue(recovered.closed_aside)
        self.assertFalse(recovered.inherited)

        conservative = (
            "地方自治法 （昭和二十二年法律第六十七号。以下この条において同じ。）により前二項を適用する。",
            enclosed + "前二項を適用する（施行日。",
            "地方自治法第一条により、" + enclosed + "前二項を適用する。",
            enclosed + "（前二項を適用する。）",
            "市町村（地方自治法第一条に規定するもの）について前二項を適用する。",
        )
        for example in conservative:
            with self.subTest(example=example):
                retained = list(citations(example, labels))[-1]
                self.assertFalse(retained.closed_aside)
                self.assertTrue(retained.inherited)

    def test_published_subsidies_reference_reaches_the_shortage_check(self):
        report = json.loads(Path("evidence/counted-reference-witnesses.json").read_bytes())
        source = report["observations"][0]["citation"]
        article = '<Article Num="14">' + xml_paragraph(1, "前提。") + xml_paragraph(2, source["text"]) + "</Article>"
        db, analyzer = analyzer_for(article)
        analyzer.titles = Titles(("地方自治法", "港湾法"))
        try:
            _, references, _, _ = analyzer.run_revision(REVISION)
            hit, = [row for row in references if row[4] == source["quote"]]
            self.assertEqual([hit[2], hit[3]], source["span"])
            self.assertEqual(hit[6], "counted-relative-insufficient-siblings")
            self.assertIn("closed explanatory parentheses", hit[13])
        finally:
            db.close()

    def test_explicit_count_and_target_modifiers_remain_distinct(self):
        rows = list(citations("前２項を準用し、第三条前二項第一号を除く。", Titles(())))
        self.assertEqual([row.quote for row in rows], ["前２項", "第三条前二項第一号"])
        self.assertEqual([row.kind for row in rows], ["counted-relative", "counted-relative"])
        self.assertFalse(rows[0].inherited)
        self.assertTrue(rows[1].inherited)

    def test_normal_analyzer_records_all_ordered_paths_in_a_single_reference(self):
        article = '<Article Num="1">' + xml_paragraph(1, "第一の規定。") + xml_paragraph(
            2, "第二の規定。") + xml_paragraph(3, "前二項を準用する。") + "</Article>"
        db, analyzer = analyzer_for(article)
        try:
            _, references, _, _ = analyzer.run_revision(REVISION)
            row, = [row for row in references if row[4] == "前二項"]
            self.assertEqual(row[5:7], ("counted-relative", "address-range-resolved"))
            self.assertEqual(json.loads(row[12]), [f"{PARAGRAPH}[1]", f"{PARAGRAPH}[2]"])
            self.assertEqual(row[9:12], ("", "", ""))
        finally:
            db.close()

    def test_deleted_sibling_quote_and_insufficient_predecessors_stay_unresolved(self):
        article = '<Article Num="1">' + xml_paragraph(1, "第一の規定。", deleted=True) + xml_paragraph(
            2, "前二項に掲げるもの。") + xml_paragraph(3, "前二項に掲げるもの。") + xml_paragraph(
            4, "「前二項」とある。") + xml_paragraph(5, "「特例。", "前二項とする。」") + "</Article>"
        db, analyzer = analyzer_for(article)
        try:
            _, references, _, _ = analyzer.run_revision(REVISION)
            rows = [row for row in references if row[4] == "前二項"]
            self.assertEqual([row[6] for row in sorted(rows, key=lambda row: row[1])], [
                "counted-relative-insufficient-siblings", "counted-relative-sibling-unavailable",
                "counted-relative-inline-quotation", "counted-relative-sentence-quotation-context",
            ])
            self.assertTrue(all(json.loads(row[12]) == [] for row in rows))
        finally:
            db.close()

    def test_following_range_and_article_container_boundary_are_separate(self):
        main = '<Chapter Num="1"><Article Num="1">' + xml_paragraph(1, "第一章。") + "</Article></Chapter>"
        main += '<Chapter Num="2"><Article Num="2">' + xml_paragraph(1, "前二条及び次二項に掲げる。")
        main += xml_paragraph(2, "第二の規定。") + xml_paragraph(3, "第三の規定。") + "</Article></Chapter>"
        db, analyzer = analyzer_for(main)
        try:
            _, references, _, _ = analyzer.run_revision(REVISION)
            context, following = [row for row in references if row[5] == "counted-relative"]
            self.assertEqual(context[6], "counted-relative-container-boundary")
            # A neighbouring citation in the same sequence needs antecedent review.
            self.assertEqual(following[6], "antecedent-or-range-unresolved")
            scope = ROOT + "/Chapter[2]/Article[1]"
            self.assertEqual(analyzer.edition(REVISION).counted_relative(scope + "/Paragraph[1]", ROOT, "次", "項", 2),
                             ("address-range-resolved", [scope + "/Paragraph[2]", scope + "/Paragraph[3]"]))
        finally:
            db.close()

    def test_supplementary_fragment_needs_original_enacting_context(self):
        article = '<Article Num="3">' + xml_paragraph(1, "前三条に定めるもののほか、政令で定める。") + "</Article>"
        db, analyzer = analyzer_for(article, area="SupplProvision")
        try:
            _, references, _, _ = analyzer.run_revision(REVISION)
            row, = [row for row in references if row[4] == "前三条"]
            self.assertEqual(row[6], "counted-relative-supplement-context")
            self.assertEqual(json.loads(row[12]), [])
        finally:
            db.close()

    def test_lean_rejects_a_gap_reversed_targets_and_wrong_direction(self):
        row = {"relative": "前二項", "quote": "前二項", "revision": REVISION,
               "path": PARAGRAPH + "[3]/ParagraphSentence[1]/Sentence[1]", "owner": PARAGRAPH + "[3]",
               "target_paths": [PARAGRAPH + "[1]", PARAGRAPH + "[2]"]}
        position = witness(row)
        identifier = "1" * 64
        with TemporaryDirectory() as directory:
            path = Path(directory) / "Claim.lean"
            for entered, expected in ((position, True), ((3, 2, False, [1, 3]), False),
                                      ((3, 2, False, [2, 1]), False), ((3, 2, True, [1, 2]), False)):
                with self.subTest(witness=entered):
                    path.write_bytes(shard_source([entered], identifier))
                    valid, output = check(path, {identifier}, axiom_free=True, namespace=NAMESPACE)
                    self.assertEqual(valid, expected, output)
        row["target_paths"][0] = ROOT + "/Article[2]/Paragraph[1]"
        with self.assertRaisesRegex(ValueError, "Different source and target sibling lists"):
            witness(row)

    @unittest.skipUnless(os.environ.get("JPLAW_CORPUS_INTEGRATION") == "1", "requires the full indexed corpus")
    def test_corpus_resolution_and_independent_xml_replay_are_reproducible(self):
        out = BytesIO()
        with sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db:
            report = evaluate(Path("data"), db, out)
        self.assertEqual(json_bytes(report), Path("evidence/counted-reference-index.json").read_bytes())
        prior_sample = json.loads(Path("evidence/citation-probability-sample.json").read_bytes())["rows"]
        expected = {identifier: length for identifier, length in (
            ("relative:04", 2), ("relative:08", 2), ("relative:13", 3),
            ("relative:19", 2), ("relative:20", 3), ("relative:22", 2))}
        cases = {(r["revision"], r["path"]): identifier for identifier, r in prior_sample.items()
                 if identifier in expected}
        receipts = out.getvalue().splitlines()
        self.assertEqual(len(receipts), report["production_references"])
        actual = {}
        for entry in receipts:
            row = json.loads(entry)
            identifier = cases.get((row["revision"], row["path"]))
            if identifier:
                self.assertEqual(row["status"], "address-range-resolved")
                actual[identifier] = len(row["target_paths"])
        self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
