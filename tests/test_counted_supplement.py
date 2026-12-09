from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import sqlite3
import unittest

from jplaw.counted_supplement import EVIDENCE, STATUS, evaluate, input_references, observation
from jplaw.counted_supplement_publication import evaluate as replay_publication


SCOPE = "/Law[1]/LawBody[1]/SupplProvision[2]"
REVISION = "505AC0000000063_20240401_000000000000000"
SOURCE = """
<Law><LawBody><SupplProvision><SupplProvisionLabel>附則</SupplProvisionLabel></SupplProvision>
<SupplProvision AmendLawNum="令和五年五月二日法律第二四号" Extract="true">
<SupplProvisionLabel>附則</SupplProvisionLabel>
<Article Num="4"><Paragraph Num="1"><ParagraphSentence><Sentence>規定。</Sentence></ParagraphSentence></Paragraph></Article>
<Article Num="5"><Paragraph Num="1"><ParagraphSentence><Sentence>規定。</Sentence></ParagraphSentence></Paragraph></Article>
<Article Num="6"><Paragraph Num="1"><ParagraphSentence><Sentence>前二条を準用する。</Sentence></ParagraphSentence></Paragraph></Article>
</SupplProvision></LawBody></Law>
""".strip().encode()


def reference(raw, position=3):
    owner = f"{SCOPE}/Article[{position}]/Paragraph[1]"
    return {"revision": REVISION, "source_sha256": sha256(raw).hexdigest(), "status": STATUS,
            "span": [0, 3], "quote": "前二条", "relative": "前二条", "owner": owner,
            "path": owner + "/ParagraphSentence[1]/Sentence[1]",
            "target_scope": SCOPE, "target_revision": REVISION, "target_paths": []}


class CountedSupplementTests(unittest.TestCase):
    def test_distinct_extracts_preserve_same_reference_but_omit_different_targets(self):
        finding = json.loads(Path("evidence/counted-supplement-publication.json").read_bytes())
        self.assertEqual([row["number"] for row in finding["promulgated_paragraphs"]], [1, 2, 3, 4])
        self.assertEqual(finding["promulgated_paragraphs"][-1]["anchor"], "DA00091")
        excerpts = finding["projections"]
        self.assertEqual(len(excerpts), 27)
        self.assertEqual(len({row["source"]["law"] for row in excerpts}), 3)
        for row in excerpts:
            self.assertEqual(row["supplement"]["extract"], "true")
            self.assertEqual(row["reference"]["quote"], "前三項")
            self.assertEqual(row["visible_paragraphs"][-1]["text"], finding["promulgated_paragraphs"][-1]["text"])
            self.assertEqual(row["legal_applicability"], "unverified")
        omitted = Counter(tuple(row["omitted_preceding_paragraph_numbers"]) for row in excerpts)
        self.assertEqual(omitted, {(2,): 19, (3,): 7, (2, 3): 1})

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires pinned source and index files")
    def test_replays_the_house_publication_comparison(self):
        report = Path("evidence/counted-supplement.json").read_bytes()
        expected = json.loads(Path("evidence/counted-supplement-publication.json").read_bytes())
        with (Path("data/counted-supplement.jsonl").open("rb") as incoming,
              sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db):
            self.assertEqual(replay_publication(Path("data"), db, report, incoming, offline=True), expected)

    def test_provenance_and_fully_visible_group(self):
        row = reference(SOURCE)
        matched, = observation([row], SOURCE, row["source_sha256"], "host", {"令和5年法律第24号": {"amendment"}},
                               {"host", "amendment"})
        self.assertEqual(matched["source_hint"]["status"], "unique-number-in-index")
        self.assertEqual(matched["source_hint"]["candidates"], ["amendment"])
        self.assertEqual(matched["supplement"]["extract"], "true")
        self.assertEqual(matched["xml_observation"], {
            "status": "address-range-resolved", "paths": [f"{SCOPE}/Article[1]", f"{SCOPE}/Article[2]"],
            "evidence_class": EVIDENCE})
        self.assertEqual(matched["legal_applicability"], "unverified")
        self.assertEqual(matched["target_paths"], [])

    def test_omitted_predecessor_or_mutated_span(self):
        prefix = '<Article Num="4"><Paragraph Num="1"><ParagraphSentence><Sentence>規定。</Sentence></ParagraphSentence>'
        raw = SOURCE.replace((prefix + "</Paragraph></Article>\n").encode(), b"")
        row = reference(raw, position=2)
        found, = observation([row], raw, row["source_sha256"], "host", {}, {"host"})
        self.assertEqual(found["xml_observation"]["status"], "counted-relative-insufficient-siblings")
        self.assertEqual(found["source_hint"]["status"], "amendment-number-unmatched")
        with self.assertRaisesRegex(ValueError, "disagrees with raw XML"):
            list(observation([{**row, "span": [1, 4]}], raw, row["source_sha256"], "host", {}, {"host"}))

    def test_receipt_fails_on_hash_mutation_or_repeated_key(self):
        line = json.dumps(reference(SOURCE)).encode() + b"\n"
        baseline = {"receipt_sha256": sha256(line).hexdigest(), "status_counts": {STATUS: 1}}
        self.assertEqual(list(input_references(BytesIO(line), baseline)), [REVISION])
        with self.assertRaisesRegex(ValueError, "does not match"):
            input_references(BytesIO(line), {**baseline, "receipt_sha256": "0" * 64})
        with self.assertRaisesRegex(ValueError, "Duplicate supplement reference"):
            input_references(BytesIO(line + line), baseline)

    @unittest.skipUnless(os.environ.get("JPLAW_CORPUS_INTEGRATION") == "1", "requires the full indexed corpus")
    def test_reproduces_all_withheld_supplement_rows(self):
        index_report = Path("evidence/counted-reference-index.json").read_bytes()
        baseline = json.loads(index_report)
        golden = json.loads(Path("evidence/counted-supplement.json").read_bytes())
        with (Path("data/counted-reference-index.jsonl").open("rb") as incoming,
              sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db):
            outgoing = BytesIO()
            report = evaluate(Path("data"), db, baseline, incoming, outgoing)
        self.assertEqual({**report, "index_report_sha256": sha256(index_report).hexdigest()}, golden)
        self.assertEqual(len(outgoing.getvalue().splitlines()), baseline["status_counts"][STATUS])
        self.assertEqual(sum(report["xml_observation_counts"].values()), report["references"])


if __name__ == "__main__":
    unittest.main()
