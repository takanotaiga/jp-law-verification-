from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.consumption_customs_history import (
    INLINE_COMMAND, NAMESPACE, RECOVERED, annex_scope, evaluate, generate,
)
from jplaw.enactments import house_document
from jplaw.prove import check
from jplaw.source import json_bytes


REPORT = Path("evidence/historical-consumption-customs-stability.json")
PROOF = Path("evidence/cases/ConsumptionCustomsHistoryCertificates.lean")
MANIFEST = Path("evidence/historical-consumption-customs-certificates.json")
INPUTS = [Path("evidence/historical-ndl-index-gaps.json"), Path("evidence/legacy-citation-comparison.json"),
          Path("research/consumption-customs-history.json")]


class ConsumptionCustomsHistoryTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_import_declaration_and_bounded_amendment_areas(self):
        report = self.report
        self.assertEqual(report["status"], RECOVERED)
        self.assertEqual(report["citation"]["address"], ["47", "2", ""])
        self.assertEqual(report["source_spans"], {"revisions": 1, "spans": 2})
        self.assertEqual(len(report["amendments"]), 7)
        self.assertEqual(Counter(row["kind"] for row in report["reviews"]),
                         {"annex-only": 6, "numbered-direct": 2, "predecessor-supplement-only": 1})
        self.assertTrue(report["source_item"]["text"].endswith("課税貨物ニ課サルル消費税"))
        relay, = [r for r in report["reviews"] if r["kind"] == "predecessor-supplement-only"]
        self.assertEqual(relay["review"]["supplement_only"]["supplement"]["articles"],
                         [[1], [32], [33], [43], [45], [46], [94]])
        self.assertEqual(report["legal_applicability"], "unverified")
        self.assertFalse(INLINE_COMMAND.fullmatch("別表第一第七号ロ中□を□に改め、第四十七条を削る。"))

    def test_kernel_rejects_amendment_reaching_the_cited_article(self):
        proof, bindings = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(bindings, manifest["bindings"])
        self.assertEqual(PROOF.read_bytes(), proof)
        self.assertEqual(sha256(REPORT.read_bytes()).hexdigest(), manifest["report_sha256"])
        ok, reason = check(PROOF, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(ok, reason)
        amended = deepcopy(self.report)
        direct = next(review for review in amended["reviews"] if review["kind"] == "numbered-direct")
        direct["scope"]["main"]["articles"].append([47])
        source, names = generate(amended)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "Altered.lean"
            path.write_bytes(source)
            valid, _ = check(path, names, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires the authoritative House editions")
    def test_offline_replay_and_truncated_annex_payload(self):
        actual = evaluate(Path("data"), *(json.loads(p.read_bytes()) for p in INPUTS), offline=True)
        expected = {k: v for k, v in self.report.items() if k != "inputs"}
        self.assertEqual(sha256(json_bytes(actual)).digest(), sha256(json_bytes(expected)).digest())
        table = next(row for row in self.report["reviews"] if row["amendment"] == "平成21年法律第10号")
        doc, _ = house_document(Path("data"), table["source"]["url"], offline=True, expanded_layout=True)
        group, = table["review"]["annexes"]
        with self.assertRaisesRegex(ValueError, "two-column row"):
            annex_scope(doc, [group["directive"], group["row"][0]])
