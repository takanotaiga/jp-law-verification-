from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from jplaw.counted_supplement_1962 import NAMESPACE, certificate_source, evaluate
from jplaw.prove import check
from jplaw.source import json_bytes


REPORT = Path("evidence/counted-supplement-1962.json")
MANIFEST = Path("evidence/counted-supplement-1962-certificates.json")
PROOF = Path("evidence/cases/CountedSupplement1962Certificates.lean")


class CountedSupplement1962Tests(unittest.TestCase):
    def setUp(self):
        self.raw = REPORT.read_bytes()
        self.report = json.loads(self.raw)

    def test_complete_projection_queue_and_lexical_variations(self):
        self.assertEqual(len(self.report["projections"]), 384)
        self.assertEqual(self.report["edition_count"], 384)
        self.assertEqual(self.report["host_laws"], 183)
        self.assertEqual(self.report["short_projections"], 382)
        self.assertEqual(self.report["host_laws_with_short_projections"], 182)
        self.assertEqual(Counter(tuple(row["omitted_preceding_numbers"]) for row in self.report["projections"]),
                         Counter({(7,): 367, (7, 8): 10, (6, 7): 4, (4, 7, 8): 1, (): 2}))
        for row in self.report["projections"]:
            short = bool(row["omitted_preceding_numbers"])
            self.assertEqual(row["legal_applicability"], "unverified")
            self.assertEqual(row["reference"]["quote"], "前八項")
            self.assertEqual(row["supplement"]["extract"], "true" if short else None)
            self.assertEqual(row["xml_only_status"],
                             "counted-relative-insufficient-siblings" if short else "address-range-resolved")
        varied = [(para["number"], difference["published_text"], difference["xml_text"])
                  for row in self.report["projections"] for para in row["retained_paragraphs"]
                  for difference in para.get("variation", ())]
        self.assertEqual(varied, [(7, "薄", "簿")] * 4)

    def test_lean_binds_every_row_and_rejects_an_incorrect_omission(self):
        report_hash = sha256(self.raw).hexdigest()
        source, bindings = certificate_source(self.report, report_hash)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(source, PROOF.read_bytes())
        self.assertEqual(bindings, manifest["bindings"])
        self.assertEqual(manifest["report_sha256"], report_hash)
        self.assertEqual(manifest["lean_sha256"], sha256(source).hexdigest())
        self.assertEqual(manifest["lean_toolchain_sha256"], sha256(Path("lean-toolchain").read_bytes()).hexdigest())
        self.assertEqual(sum(group["projections"] for group in bindings.values()), 384)
        accepted, diagnostic = check(PROOF, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(accepted, diagnostic)

        mutated = deepcopy(self.report)
        row = next(row for row in mutated["projections"] if row["omitted_preceding_numbers"] == [7])
        row["omitted_preceding_numbers"] = [6]
        false_source, false_bindings = certificate_source(mutated, sha256(json_bytes(mutated)).hexdigest())
        with TemporaryDirectory() as directory:
            path = Path(directory) / "FalseOmission.lean"
            path.write_bytes(false_source)
            accepted, diagnostic = check(path, false_bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertFalse(accepted, diagnostic)
        self.assertIn("rfl", diagnostic)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires pinned House and XML files")
    def test_replays_original_and_all_384_raw_projections(self):
        report = Path("evidence/counted-supplement.json").read_bytes()
        with (Path("data/counted-supplement.jsonl").open("rb") as receipt,
              sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db):
            recreated = evaluate(Path("data"), db, report, receipt, offline=True)
        self.assertEqual(json_bytes(recreated), self.raw)


if __name__ == "__main__":
    unittest.main()
