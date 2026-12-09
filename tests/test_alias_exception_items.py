from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import sqlite3
from types import SimpleNamespace
import unittest

from jplaw.alias_exception_items import (
    ANCHOR_06_PATH, ANCHOR_06_REVISION, EXCEPTION, ITEM_PRESENT, MAIN, anchor_address,
    declarations, evaluate, source_decision,
)
from jplaw.cite import Titles
from jplaw.source import json_bytes


REPORT = Path("evidence/alias-exception-items.json")
BODY = "氏名を変更する場合にあつては、変更後の許可所持者が、法第四十六条の六第二項各号（第九号を除く。）に掲げる者に該当しない旨の宣誓書"
DECLARATION_PATH = MAIN + "/Article[1]/Paragraph[1]/ParagraphSentence[1]/Sentence[1]"
USE_PATH = MAIN + "/Article[3]/Paragraph[1]/Item[2]/ItemSentence[1]/Sentence[1]"
TITLE = "家畜伝染病予防法"
TARGET = "326AC1000000166_20260701_508AC0000000020"


def engine():
    names = {TITLE: {"target-law"}}
    return SimpleNamespace(titles=Titles(names), title_names=names, revisions={"source": ("source-law",)},
                           inventory={"source-law": ("source", "CurrentEnforced", "None"),
                                      "target-law": (TARGET, "CurrentEnforced", "None")})


def declaration_rows(text):
    return {DECLARATION_PATH: text}, {DECLARATION_PATH: ("Sentence", "1", 0, 0, 0)}


def context(text):
    return (USE_PATH, USE_PATH.rsplit("/", 2)[0], MAIN, "3", "1", "2", 1, 0, text)


class AliasExceptionItemsTest(unittest.TestCase):
    def test_narrow_pattern_binds_the_bare_item_to_the_explicit_article_and_paragraph(self):
        match, = EXCEPTION.finditer(BODY)
        self.assertEqual(list(match.span("item")), [40, 43])
        self.assertEqual(match["item"], "第九号")
        self.assertEqual(match["head"], "法第四十六条の六第二項各号")
        self.assertEqual(anchor_address(match), ("46_6", "2", "9"))
        for sample in ("家畜伝染病予防法第四十六条の六第二項各号（第九号を除く。）",
                       "法第四十六条の六第二項各号（第九号及び第十号を除く。）",
                       "法第四十六条の六各号（第九号を除く。）",
                       "法第四十六条の六第二項各号（第九号の規定を準用する。）"):
            self.assertIsNone(EXCEPTION.search(sample), sample)

    def test_scope_and_conflicting_aliases_fail_closed(self):
        model = engine()
        text, nodes = declaration_rows(f"{TITLE}（以下「法」という。）第二条を適用する。")
        bound = declarations(model, {}, text, nodes)
        match, = EXCEPTION.finditer(BODY)
        self.assertEqual(source_decision(model, "source", context(BODY), match, bound, 2),
                         ("target-body-unavailable", TARGET))
        self.assertEqual(source_decision(model, "source", context(BODY), match, bound, 0),
                         ("target-body-unavailable", TARGET))
        later = [{**bound[0], "position": 3}]
        self.assertEqual(source_decision(model, "source", context(BODY), match, later, 2),
                         ("alias-declaration-follows-use", ""))
        local, local_nodes = declaration_rows(f"{TITLE}（以下この条において「法」という。）第二条を適用する。")
        local_binding = declarations(model, {}, local, local_nodes)
        self.assertEqual(local_binding[0]["status"], "unverified-declaration-scope")
        self.assertEqual(source_decision(model, "source", context(BODY), match, bound + local_binding, 2),
                         ("multiple-alias-declarations", ""))
        embedded = "「" + BODY + "」"
        inside, = EXCEPTION.finditer(embedded)
        self.assertEqual(source_decision(model, "source", context(embedded), inside, bound, 2),
                         ("quoted-inactive-or-embedded-context", ""))
        model.inventory["source-law"] = ("newer", "CurrentEnforced", "None")
        self.assertEqual(source_decision(model, "source", context(BODY), match, bound, 2),
                         ("source-not-the-in-force-snapshot-edition", ""))

    def test_conflicting_printed_number_blocks_a_title_only_inference(self):
        model = engine()
        text, nodes = declaration_rows(f"{TITLE}（昭和二十六年法律第百六十六号。以下「法」という。）第二条を適用する。")
        identities = {"昭和26年法律第166号": {"other-law"}}
        binding, = declarations(model, identities, text, nodes)
        self.assertEqual(binding["status"], "title-and-number-not-independently-coincident")
        agree, = declarations(model, {"昭和26年法律第166号": {"target-law"}}, text, nodes)
        self.assertEqual(agree["status"], "explicit-unique-main-provision-alias")

    def test_exact_original_anchor_distinguishes_the_external_item_from_the_self_lookup(self):
        report = json.loads(REPORT.read_bytes())
        row = report["anchor_06"]
        self.assertEqual(report["exception_occurrences"], 48)
        self.assertEqual(report["source_laws_with_occurrences"], 13)
        self.assertEqual(report["status_counts"], {
            ITEM_PRESENT: 14, "outside-main-provision-prose": 7, "source-not-the-in-force-snapshot-edition": 27,
        })
        self.assertEqual(report["legacy_status_of_present_items"], {"address-absent": 8, "address-resolved": 6})
        self.assertEqual(report["legacy_resolved_link_comparisons"], {"different-address": 6})
        self.assertEqual(row["revision"], ANCHOR_06_REVISION)
        self.assertEqual(row["path"], ANCHOR_06_PATH)
        self.assertEqual(row["sentence"], BODY)
        self.assertEqual(row["source_sha256"], "65915d4105d5665732e8cdd04aa55e2318f121f4ffe157a7eec493144b5a5345")
        alias, = row["declarations"]
        self.assertEqual(alias["quote"], f"{TITLE}（以下「法」という。）")
        self.assertEqual(alias["law_candidates"], ["326AC1000000166"])
        self.assertEqual(row["target_revision"], TARGET)
        self.assertEqual(row["target_sha256"], "03aea8eff1a1763629ea2799b90a938ee036b3bde545f13cb10d2d00b1fb267d")
        self.assertEqual(row["target_identity"]["title"], TITLE)
        self.assertEqual(row["target_identity"]["law_number"], "昭和二十六年法律第百六十六号")
        self.assertEqual(row["target_hierarchy"][-1]["active_paths"],
                         [MAIN + "/Chapter[5]/Article[2]/Paragraph[2]/Item[9]"])
        self.assertEqual(row["legacy"]["status"], "address-absent")
        self.assertEqual(row["legacy"]["address"], ["56_14", "1", "9"])
        self.assertEqual(row["status"], ITEM_PRESENT)
        self.assertEqual(row["legal_applicability"], "unverified")

    @unittest.skipUnless(os.environ.get("JPLAW_ALIAS_EXCEPTION_INTEGRATION") == "1", "requires the pinned corpus")
    def test_full_corpus_and_raw_source_projections_replay(self):
        receipt = BytesIO()
        with sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db:
            report = evaluate(Path("data"), db, receipt)
        self.assertEqual(json_bytes(report), REPORT.read_bytes())
        raw = receipt.getvalue()
        self.assertEqual(sha256(raw).hexdigest(), report["receipt_sha256"])
        rows = [json.loads(line) for line in raw.splitlines()]
        self.assertEqual(len(rows), report["exception_occurrences"])
        self.assertEqual(len({(r["revision"], r["path"], *r["span"]) for r in rows}), len(rows))
