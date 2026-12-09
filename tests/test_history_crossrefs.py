import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.history_crossrefs import source_witnesses, target_result
from jplaw.history_text import read_history_body
from jplaw.cite import Edition


class HistoricalCrossReferenceTests(unittest.TestCase):
    def test_targets_distinguish_unavailable_body_and_unavailable_main(self):
        revision = "revision"
        address = ["16", "1", "1"]
        self.assertEqual(target_result(revision, address, None, None)["status"], "body-unavailable")
        self.assertEqual(target_result(revision, address, Edition([]), "sha")["status"], "main-provision-unavailable")

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires pinned historical XML")
    def test_resume_checks_bytes_and_restores_a_damaged_receipt(self):
        report = json.loads(Path("evidence/history-source-context-audit.json").read_bytes())
        source = report["changed_references"][0]["reference"]
        revision, checksum = source["revision"], source["source_sha256"]
        _, raw = read_history_body(Path("data"), revision)
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            cache = root / "cache"
            body = root / "api/historical-text" / f"{revision}.xml"
            body.parent.mkdir(parents=True)
            body.write_bytes(raw)
            first, resumed = source_witnesses(root, revision, checksum, cache, "extractor")
            self.assertFalse(resumed)
            self.assertTrue(first)
            self.assertEqual(source_witnesses(root, revision, checksum, cache, "extractor"), (first, True))
            receipt = cache / f"{revision}.json"
            bad = json.loads(receipt.read_bytes())
            bad["witnesses"][0][1] += "（置換）"
            receipt.write_text(json.dumps(bad), encoding="utf-8")
            self.assertEqual(source_witnesses(root, revision, checksum, cache, "extractor"), (first, False))
            self.assertEqual(source_witnesses(root, revision, checksum, cache, "new extractor"), (first, False))
            body.write_bytes(raw + b" ")
            with self.assertRaisesRegex(ValueError, "Acquisition hash mismatch"):
                source_witnesses(root, revision, checksum, cache, "new extractor")
