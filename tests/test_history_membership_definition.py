from base64 import b32encode
from copy import deepcopy
from gzip import decompress
from hashlib import sha1, sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.history_membership_definition import (
    LEAN, MANIFEST, NAMESPACE, REPORT, evaluate, generate, source_roles, target_rows,
)
from jplaw.legacy_egov import RETAINED_CAPTURES
from jplaw.prove import check
from jplaw.source import json_bytes


class HistoricalMembershipDefinitionTest(unittest.TestCase):
    def setUp(self):
        self.retained = REPORT.read_bytes()
        self.report = json.loads(self.retained)

    def test_common_definition_and_two_distinct_statutory_roles(self):
        adr, detention = self.report["sources"]
        target = self.report["target"]
        self.assertEqual((adr["source_article"], adr["item"]["address"]), ("7", ["1", "8"]))
        self.assertEqual((detention["source_article"], detention["item"]["address"]), ("103", ["2", "2"]))
        self.assertEqual(adr["source_role"]["role"], "certification-disqualification")
        self.assertIn("五年を経過しない者", adr["source_role"]["local_status_tail"])
        self.assertEqual(detention["source_role"]["role"], "conditional-rehabilitation-consideration")
        self.assertIn("社会復帰に支障があると認められる受刑者", detention["paragraph"]["text"])
        self.assertIn("第八十二条を第百三条とする", detention["renumbering"]["directive"][1])
        self.assertEqual(target["item"]["address"], ["1", "6"])
        self.assertEqual(target["item"]["text"], "暴力団員　暴力団の構成員をいう。")
        self.assertEqual(target["date_api_gap"]["asof"]["error"]["code"], "400044")
        self.assertEqual(target["date_api_gap"]["revisions"]["count"], 0)
        self.assertEqual(self.report["legal_applicability"], "unverified")
        before, after = target["legacy"]
        self.assertLess(before["date_jst"], self.report["date"])
        self.assertLess(self.report["date"], after["date_jst"])
        for capture in (before, after):
            receipt = capture["receipt"]
            raw = decompress((RETAINED_CAPTURES / f"{receipt['sha256']}.html.gz").read_bytes())
            self.assertEqual(sha256(raw).hexdigest(), receipt["sha256"])
            self.assertEqual(b32encode(sha1(raw).digest()).decode(), receipt["cdx_record"]["digest"])
            self.assertEqual(target_rows(target["original"]["item"], target["first_exact_xml"]["units"], capture["units"]), target["item"])

    def test_wrong_legal_scope_and_wrong_target_rejected(self):
        for row in self.report["sources"]:
            kind, ref, lead, text = row["kind"], row["reference"], row["paragraph"]["text"], row["item"]["text"]
            suffix = "五年を経過しない者" if kind == "adr" else "であること。"
            changed = text.replace(suffix, "でなくなった者")
            a, b = ref["span"]
            self.assertEqual(changed[a:b], ref["quote"])
            with self.assertRaisesRegex(ValueError, "receiving scope"):
                source_roles(kind, lead, changed, ref)
        target = self.report["target"]
        misnumbered = deepcopy(target["legacy"][0]["units"])
        misnumbered[6]["label"] = "五"
        with self.assertRaisesRegex(ValueError, "complete numbered target"):
            target_rows(target["original"]["item"], target["first_exact_xml"]["units"], misnumbered)

    def test_lean_rejects_overlapping_scope_and_changed_historical_item(self):
        proof, ids = generate(self.report)
        self.assertEqual(proof, LEAN.read_bytes())
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(manifest["bindings"], ids)
        self.assertEqual(manifest["report_sha256"], sha256(self.retained).hexdigest())
        self.assertEqual(manifest["lean_sha256"], sha256(proof).hexdigest())
        valid, output = check(LEAN, ids, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        same_name_wrong_item, wrong_scope = deepcopy(self.report), deepcopy(self.report)
        same_name_wrong_item["target"]["legacy"][0]["units"][6]["text"] = "暴力団員　指定暴力団の構成員をいう。"
        wrong_scope["amendment_blocks"][0]["candidate_articles"].append(2)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "IncorrectDefinition.lean"
            for mutated in (same_name_wrong_item, wrong_scope):
                proof, ids = generate(mutated)
                path.write_bytes(proof)
                valid, output = check(path, ids, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid, output)
                self.assertIn("rfl", output)

    @unittest.skipUnless(os.environ.get("JPLAW_PUBLICATION_INTEGRATION") == "1", "requires pinned official and CDX caches")
    def test_original_exact_edition_api_and_cdx_replay(self):
        self.assertEqual(json_bytes(evaluate(Path("data"), offline=True)), self.retained)


if __name__ == "__main__":
    unittest.main()
