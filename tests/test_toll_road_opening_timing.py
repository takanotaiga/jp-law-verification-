import copy
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from jplaw.prove import check
from jplaw.source import digest, json_bytes
from jplaw.toll_road_opening_timing import (
    CURRENT, NAMESPACE, PROJECTED, checked_sample, generate, inspect_chain, run,
)


REPORT = Path("evidence/toll-road-opening-timing.json")
CERTIFICATES = Path("evidence/cases/TollRoadOpeningTimingCertificates.lean")
MANIFEST = Path("evidence/toll-road-opening-timing.manifest.json")
SOURCES = Path("evidence/toll-road-opening-sources.json")
SAMPLE = Path("evidence/opposition-probability-review.json")
CLAUSE = "Paragraph[{number}]/ParagraphSentence[1]/Sentence[1]"


class TollRoadOpeningTimingTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_source_rejects_changed_inspection_reference_or_trigger(self):
        host, roads, ministry = (self.report[group]["articles"] for group in ("host", "road_act", "ministry_rule"))
        self.assertEqual(inspect_chain(host, roads, ministry), self.report["operative_chain"])
        for paragraph, old, new in ((1, "第二十七条第一項", "第二十七条第二項"), (2, "前項の通知を受けた", "")):
            changed = copy.deepcopy(host)
            rows = changed["29"]["sentence_rows"]
            address = CLAUSE.format(number=paragraph)
            self.assertIn(old, rows[address])
            rows[address] = rows[address].replace(old, new)
            with self.assertRaisesRegex(ValueError, "reviewed operative clause has changed"):
                inspect_chain(changed, roads, ministry)

    def test_frozen_sample_rejects_mutated_quote(self):
        spec = json.loads(SOURCES.read_bytes())
        original = SAMPLE.read_bytes()
        changed = json.loads(original)
        row, = [row for row in changed["review"] if row["revision"] == CURRENT]
        row["anchors"][0]["span"][0] += 1
        with self.assertRaisesRegex(ValueError, "frozen fingerprint"):
            checked_sample(json_bytes(changed), spec, self.report["host"]["articles"], self.report["host"], self.report)

    def test_unenforced_edition_is_excluded_from_bindings(self):
        history = self.report["history"]
        self.assertEqual(history["status_counts"], {"PreviousEnforced": 17, "CurrentEnforced": 1, "UnEnforced": 1})
        self.assertEqual(len({row["article_projection_sha256"] for row in history["editions"]}), 1)
        projected, = [row for row in history["editions"] if row["source"]["revision"] == PROJECTED]
        self.assertEqual(projected["release_channel"], "official-bulk-projection")
        for record in json.loads(MANIFEST.read_bytes())["bindings"].values():
            self.assertEqual(len(record["enforced_host_editions_with_matching_projection"]), 18)
            self.assertNotIn(PROJECTED, record["enforced_host_editions_with_matching_projection"])

    def test_kernel_rejects_missing_work_or_inspection_precedence(self):
        lean, bindings = generate(self.report)
        self.assertEqual(CERTIFICATES.read_bytes(), lean)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(manifest["lean_sha256"], digest(CERTIFICATES))
        self.assertEqual(manifest["report_sha256"], digest(REPORT))
        self.assertEqual(manifest["bindings"], bindings)
        valid, output = check(CERTIFICATES, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        with TemporaryDirectory() as directory:
            candidate = Path(directory) / "Mutation.lean"
            for old, changed in (("inspection.work = work", "True"), ("inspection.rank < opening", "inspection.rank ≤ opening")):
                self.assertIn(old.encode(), lean)
                candidate.write_bytes(lean.replace(old.encode(), changed.encode(), 1))
                valid, output = check(candidate, bindings, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid, output)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires official XML and publications")
    def test_replay_sources(self):
        with sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db:
            replayed = run(Path("data"), db, SOURCES.read_bytes(), SAMPLE.read_bytes(), offline=True)
        self.assertEqual(REPORT.read_bytes(), json_bytes(replayed))
