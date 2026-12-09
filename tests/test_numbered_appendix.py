from io import BytesIO
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from jplaw.cite import Titles
from jplaw.numbered_appendix import (
    Address, Holdings, MAIN, ROOT, check_projection, evaluate, label_address, references, source_projection,
)
from jplaw.numbered_appendix_delta import compare
from jplaw.source import digest, json_bytes


REVISION = "source"
EXTERNAL = "external"
PATH = ROOT + "AppdxTable[1]"
FORM = ROOT + "AppdxStyle[1]"


def target(path, kind, title, *, revision=REVISION, inactive=0):
    return revision, path, kind, "", title, inactive, 0, 0


def engine():
    return SimpleNamespace(revisions={REVISION: ("A",), EXTERNAL: ("B",)},
                           title_names={"対象法": {"A"}, "関連法": {"B"}},
                           titles=Titles(("対象法", "関連法")),
                           law_numbers={"昭和22年法律第67号": {"B"}},
                           inventory={"A": (REVISION, "CurrentEnforced", "None"),
                                      "B": (EXTERNAL, "CurrentEnforced", "None")})


class NumberedAppendixTest(unittest.TestCase):
    def test_recognizes_branches_and_reading_directions_without_merging_caption(self):
        cases = (
            ("別表第一の二（第三条関係）", "table", ("1", "2")),
            ("別表第１ノ２", "table", ("1", "2")),
            ("別記第九号の二様式", "form", ("9", "2")),
            ("別記様式第九号の二", "form", ("9", "2")),
            ("第９号様式の２", "form", ("9", "2")),
            ("（別記第１号様式）", "form", ("1",)),
        )
        for label, kind, number in cases:
            with self.subTest(label=label):
                self.assertEqual(label_address(label, kind), Address(kind, number))
        self.assertIsNone(label_address("別表第三の附表", "table"))
        self.assertIsNone(label_address("別表三外国ニ於ケル", "table"))
        self.assertIsNone(label_address("別表第一", "form"))

    def test_conflicting_labels_and_inactive_targets_preserve_their_paths(self):
        rows = [
            target(PATH, "AppdxTable", "別表第一"),
            target(ROOT + "AppdxTable[2]", "AppdxTable", "別表第１"),
            target(ROOT + "AppdxTable[3]", "AppdxTable", "別表第二", inactive=1),
            target(ROOT + "AppdxTable[4]", "AppdxTable", "索引"),
            target(ROOT + "SupplProvision[1]/SupplProvisionAppdxTable[1]", "AppdxTable", "別表第四"),
        ]
        holdings = Holdings(rows)
        self.assertEqual(holdings.resolve(REVISION, Address("table", ("1",))),
                         ("normalized-appendix-label-collision", [PATH, ROOT + "AppdxTable[2]"]))
        self.assertEqual(holdings.resolve(REVISION, Address("table", ("2",))),
                         ("appendix-inactive", [ROOT + "AppdxTable[3]"]))
        self.assertEqual(holdings.resolve(REVISION, Address("table", ("4",))), ("unparsed-target-labels", []))

    def test_printed_label_controls_kind_and_keeps_cross_type_collisions(self):
        notes = ROOT + "AppdxNote[1]"
        typed_table = target(FORM, "AppdxStyle", "別表第一")
        typed_form = target(notes, "AppdxNote", "（別記第三号様式）")
        holdings = Holdings([typed_table, typed_form])
        self.assertEqual(holdings.resolve(REVISION, Address("table", ("1",))),
                         ("displayed-appendix-present", [FORM]))
        self.assertEqual(holdings.resolve(REVISION, Address("form", ("3",))),
                         ("displayed-appendix-present", [notes]))
        with_collision = Holdings([typed_table, typed_form, target(PATH, "AppdxTable", "別表第１")])
        self.assertEqual(with_collision.resolve(REVISION, Address("table", ("1",))),
                         ("normalized-appendix-label-collision", [FORM, PATH]))

    def test_qualifies_explicit_owner_and_does_not_assume_an_antecedent(self):
        holdings = Holdings([
            target(PATH, "AppdxTable", "別表第一"),
            target(PATH, "AppdxTable", "別表第二", revision=EXTERNAL),
        ])
        cases = (
            ("この法律の別表第１の規定を適用する。", MAIN, "displayed-appendix-present", REVISION),
            ("関連法別表第二の規定を適用する。", MAIN, "displayed-appendix-present", EXTERNAL),
            ("関連法（昭和二十二年法律第六十七号）別表第二。", MAIN, "displayed-appendix-present", EXTERNAL),
            ("別表第一を参照する。", MAIN, "displayed-appendix-present", REVISION),
            ("関連法第一条の規定に基づき、別表第一に掲げる。", MAIN, "antecedent-or-range-unresolved", ""),
            ("改正前の関連法別表第二の規定による。", MAIN, "historical-or-substitution-appendix-context", ""),
            ("旧関連法別表第二の規定による。", MAIN, "historical-or-substitution-appendix-context", ""),
            ("関連法別表第二の三の項に掲げる。", MAIN, "table-row-or-tariff-address-unverified", ""),
            ("関連法別表第一〇〇一・一一号に掲げる。", MAIN, "table-row-or-tariff-address-unverified", ""),
            ("「別表第一」とする。", MAIN, "quoted-or-inactive-appendix-reference", ""),
            ("この法律の別表第一に従う。", ROOT + "SupplProvision[1]", "supplementary-appendix-owner-unverified", ""),
            ("この法律の附則別表第一に従う。", MAIN, "supplementary-appendix-owner-unverified", ""),
        )
        for text, scope, status, revision in cases:
            with self.subTest(text=text):
                row, = references(engine(), holdings, (REVISION, "sentence", scope, 1, 0, text))
                self.assertEqual((row["status"], row["target_revision"]), (status, revision))
                start, end = row["span"]
                self.assertEqual(text[start:end], row["quote"])
        historical = engine()
        historical.inventory["A"] = ("later", "CurrentEnforced", "None")
        row, = references(historical, holdings, (REVISION, "sentence", MAIN, 1, 0, "関連法別表第二。"))
        self.assertEqual(row["status"], "cross-law-edition-unverified")

    def test_independent_expat_preserves_printed_title_and_rejects_path_or_text_mutation(self):
        raw = """<Reply><Law><LawBody><MainProvision><Paragraph><ParagraphSentence>
        <Sentence>別表<Ruby>第一<Rt>だいいち</Rt></Ruby>を適用する。</Sentence>
        </ParagraphSentence></Paragraph></MainProvision>
        <AppdxTable Num="1"><AppdxTableTitle>別表<Ruby>第一<Rt>だいいち</Rt></Ruby></AppdxTableTitle></AppdxTable>
        <SupplProvision><SupplProvisionAppdxTable><SupplProvisionAppdxTableTitle>別表第一</SupplProvisionAppdxTableTitle>
        </SupplProvisionAppdxTable></SupplProvision></LawBody></Law></Reply>""".encode()
        source = MAIN + "/Paragraph[1]/ParagraphSentence[1]/Sentence[1]"
        expected = {source: "別表第一を適用する。"}
        targets, sentences, _ = source_projection(raw)
        self.assertEqual(targets, {PATH: ("AppdxTable", "1", "別表第一", 0, 0, 0)})
        self.assertEqual(sentences, expected)
        labels = [(path, *values) for path, values in targets.items()]
        check_projection(REVISION, raw, labels, expected)
        with self.assertRaisesRegex(ValueError, "original XML"):
            check_projection(REVISION, raw, labels, {source: "別表第二を適用する。"})
        with self.assertRaisesRegex(ValueError, "original XML"):
            check_projection(REVISION, raw, [(FORM, *labels[0][1:])], expected)
        with self.assertRaisesRegex(ValueError, "DTD"):
            source_projection(b"<!DOCTYPE Law><Law/>")

    def test_nested_table_number_and_top_level_branch_have_distinct_evidence(self):
        raw = """<Law><LawBody><AppdxTable><AppdxTableTitle>別表第一</AppdxTableTitle>
        <TableStruct><TableStructTitle>一　国内</TableStructTitle></TableStruct>
        <TableStruct Hide="true"><TableStructTitle>一　非表示</TableStructTitle></TableStruct>
        </AppdxTable></LawBody></Law>""".encode()
        _, _, tables = source_projection(raw)
        source = target(PATH, "AppdxTable", "別表第一")
        subtable = PATH + "/TableStruct[1]"
        key = Address("table", ("1", "1"))
        holdings = Holdings([source])
        self.assertEqual(holdings.resolve_subtable(REVISION, key, tables, *holdings.resolve(REVISION, key)),
                         ("displayed-nested-table-present", [subtable]))
        top_level = ROOT + "AppdxTable[2]"
        populated = Holdings([source, target(top_level, "AppdxTable", "別表第一の一")])
        self.assertEqual(populated.resolve_subtable(REVISION, key, tables, *populated.resolve(REVISION, key)),
                         ("appendix-target-shape-ambiguous", [top_level, subtable]))

    def test_delta_requires_identical_source_occurrences_even_if_hashes_are_recomputed(self):
        absent, present = "displayed-appendix-name-absent", "displayed-appendix-present"
        source = {"revision": REVISION, "path": "a", "span": [0, 4], "quote": "別表第一",
                  "kind": "table", "number": ["1"], "source_sha256": "source"}
        old = {**source, "status": absent, "target_paths": []}
        new = {**source, "status": present, "target_paths": [FORM]}
        metadata = {"asof": "date", "bulk_sha256": "source", "indexed_revisions": 1, "indexed_sentences": 1,
                    "reference_count": 1}
        with TemporaryDirectory() as scratch:
            folder = Path(scratch)
            before, after = folder / "before.jsonl", folder / "after.jsonl"
            previous, current = folder / "previous.json", folder / "current.json"
            before.write_text(json.dumps(old) + "\n")
            previous.write_bytes(json_bytes({**metadata, "receipt_sha256": digest(before), "status_counts": {absent: 1}}))
            after.write_text(json.dumps(new) + "\n")
            current.write_bytes(json_bytes({**metadata, "receipt_sha256": digest(after), "status_counts": {present: 1}}))
            self.assertEqual(compare(previous, before, current, after)["formerly_absent_now_with_structural_match"], 1)
            after.write_text(json.dumps({**new, "path": "b"}) + "\n")
            current.write_bytes(json_bytes({**metadata, "receipt_sha256": digest(after), "status_counts": {present: 1}}))
            with self.assertRaisesRegex(ValueError, "occurrence identity changed"):
                compare(previous, before, current, after)

    @unittest.skipUnless(os.environ.get("JPLAW_APPENDIX_INTEGRATION") == "1", "requires the pinned corpus")
    def test_full_corpus_receipt_replays(self):
        stream = BytesIO()
        with sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db:
            report = evaluate(Path("data"), db, stream)
        self.assertEqual(json_bytes(report), Path("evidence/numbered-appendix-references.json").read_bytes())
        rows = [json.loads(line) for line in stream.getvalue().splitlines()]
        self.assertEqual(len(rows), report["reference_count"])
        self.assertEqual(len({(r["revision"], r["path"], *r["span"]) for r in rows}), len(rows))
