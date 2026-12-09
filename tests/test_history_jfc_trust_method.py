from base64 import b32encode
from copy import deepcopy
from gzip import decompress
from hashlib import sha1, sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.history_jfc_trust_method import LEAN, MANIFEST, NAMESPACE, REPORT, evaluate, generate, reconcile_target, source_scope
from jplaw.legacy_egov import RETAINED_CAPTURES
from jplaw.prove import check
from jplaw.source import json_bytes


class HistoryJFCTrustMethodTest(unittest.TestCase):
    def setUp(self):
        self.retained = REPORT.read_bytes()
        self.report = json.loads(self.retained)

    def test_current_restriction_supported_by_all_numbered_target_units(self):
        source, target = self.report["source"], self.report["target"]
        self.assertEqual(self.report["date"], "2015-05-29")
        self.assertEqual(source["reference"]["span"], [31, 49])
        self.assertEqual(source["scope"]["relative"]["text"], "同号")
        self.assertIn("注（１１）", source["scope"]["restriction"]["text"])
        self.assertIn("業務の全部を受託しなければならない。", source["scope"]["duty"]["text"])
        self.assertEqual(target["item"]["address"], ["3", "", "1"])
        self.assertEqual(reconcile_target(target["original"]["units"], target["legacy"]["units"], target["comparison"]["units"]),
                         target["item"])
        self.assertLess(target["legacy"]["date_jst"], self.report["date"])
        self.assertLess(self.report["date"], target["comparison"]["xml"]["date"])
        self.assertEqual(len(target["amendments"]), 5)
        self.assertTrue(all(3 not in amend["candidate_articles"] for amend in target["amendments"]))
        self.assertIn("第三条第三号", target["original"]["separate_item_3_transition"][1])
        self.assertEqual(target["unavailable_exact_date_api"]["http_status"], 400)
        self.assertIn("400044", target["unavailable_exact_date_api"]["body"])
        self.assertEqual(self.report["legal_applicability"], "unverified")
        receipt = target["legacy"]["capture"]
        raw = decompress((RETAINED_CAPTURES / f"{receipt['sha256']}.html.gz").read_bytes())
        self.assertEqual(sha256(raw).hexdigest(), receipt["sha256"])
        self.assertEqual(b32encode(sha1(raw).digest()).decode(), receipt["cdx_record"]["digest"])

    def test_preserved_parent_span_fails_for_changed_scope_or_reference(self):
        source = self.report["source"]
        text, ref = source["paragraph"]["text"], source["reference"]
        start, stop = ref["span"]
        for needle, alternative in (("同号に規定する", "第二号に規定する"), ("ものに限る。", "ものとする。"),
                                    ("全部を受託", "一部を受託")):
            changed = text.replace(needle, alternative, 1)
            self.assertEqual(ref["quote"], changed[start:stop])
            with self.assertRaisesRegex(ValueError, "named reference, local narrow scope, or collection duty"):
                source_scope(changed, ref)
        target = self.report["target"]
        swapped = deepcopy(target["legacy"]["units"])
        swapped[1], swapped[2] = swapped[2], swapped[1]
        with self.assertRaisesRegex(ValueError, "three ordered items"):
            reconcile_target(target["original"]["units"], swapped, target["comparison"]["units"])

    def test_lean_rejects_wrong_item_disjoint_scope_and_source_span(self):
        payload, bindings = generate(self.report)
        record = json.loads(MANIFEST.read_bytes())
        self.assertEqual(payload, LEAN.read_bytes())
        self.assertEqual(bindings, record["bindings"])
        self.assertEqual(sha256(self.retained).hexdigest(), record["report_sha256"])
        self.assertEqual(sha256(payload).hexdigest(), record["lean_sha256"])
        valid, log = check(LEAN, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, log)
        wrong_item, scope_overlap, wrong_span = (deepcopy(self.report) for _ in range(3))
        wrong_item["target"]["item"]["text"] = self.report["target"]["legacy"]["units"][2]["text"]
        scope_overlap["target"]["amendments"][0]["candidate_ranges"].append([2, 4])
        wrong_span["source"]["scope"]["quote"]["span"][1] -= 1
        with TemporaryDirectory() as directory:
            path = Path(directory) / "IncorrectTrustRelation.lean"
            for mutant in (wrong_item, scope_overlap, wrong_span):
                payload, bindings = generate(mutant)
                path.write_bytes(payload)
                valid, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid, log)
                self.assertIn("rfl", log)

    @unittest.skipUnless(os.environ.get("JPLAW_PUBLICATION_INTEGRATION") == "1", "requires pinned official and CDX caches")
    def test_pins_and_exact_dated_corpus_citation_replay(self):
        self.assertEqual(json_bytes(evaluate(Path("data"), offline=True)), self.retained)


if __name__ == "__main__":
    unittest.main()
