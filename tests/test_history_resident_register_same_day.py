from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

from jplaw.history_resident_register_same_day import (
    LEAN, MANIFEST, MISSING, NAMESPACE, REPORT, SOURCE_SPECS, evaluate, generate, referenced_sentence,
)
from jplaw.history_text import read_history_body
from jplaw.prove import check
from jplaw.source import json_bytes


class ResidentRegisterSameDayTest(unittest.TestCase):
    def setUp(self):
        self.retained = REPORT.read_bytes()
        self.report = json.loads(self.retained)

    def test_two_distinct_source_conditions_preexist_and_define_the_same_target(self):
        health, sailor = self.report["sources"]
        self.assertEqual((health["site"]["article"], health["site"]["address"], health["site"]["span"]), ("24", ["1", "9"], [71, 94]))
        self.assertEqual((sailor["site"]["article"], sailor["site"]["address"], sailor["site"]["span"]), ("12", ["1"], [102, 125]))
        self.assertIn("被保険者の住所", health["site"]["text"])
        self.assertIn("この限りでない", sailor["site"]["exception_context"])
        for row in (health, sailor):
            self.assertEqual(row["site"], row["older_site"])
            self.assertTrue(row["older_asof"]["revision"].endswith("508M60000100054"))
            self.assertTrue(row["current_asof"]["revision"].endswith("508M60000100053"))
        target = self.report["target"]
        siblings, controls = target["exact_siblings"], target["date_selected"]
        self.assertEqual((len(siblings), len(controls)), (2, 4))
        self.assertTrue(all(row["article"] == controls[0]["article"] for row in siblings + controls))
        self.assertEqual(target["definition"]["address"], ["4"])
        self.assertIn("（以下「機構保存本人確認情報」という。）", target["definition"]["text"])
        self.assertEqual(controls[1]["receipt"]["sha256"], siblings[1]["receipt"]["sha256"])
        self.assertEqual(target["missing_revision"], MISSING)
        self.assertEqual(len(target["missing_exact_receipts"]), 2)
        self.assertNotIn(MISSING, [row["receipt"]["revision"] for row in siblings + controls])
        scopes = self.report["publications"]
        self.assertEqual([len(r["directives"]) for r in scopes["act96"]["schedule_regions"]], [4, 3])
        self.assertEqual(len(scopes["act38"]["schedule_regions"][0]["directives"]), 23)
        self.assertEqual(len(scopes["act66"]["schedule_regions"][0]["directives"]), 1)
        self.assertIn("第六条及び第七条の規定", scopes["act96"]["commencement_exception"][1])
        self.assertIn("附則第三十二条及び第三十三条の規定", scopes["act96"]["commencement_exception"][1])
        notice = scopes["act96_commencement_notice"]
        self.assertEqual(notice["date"], "2026-06-01")
        self.assertIn("第６条による改正後", notice["statement_without_layout_whitespace"])
        self.assertIn("（令和８年厚生労働省令第53号。", notice["statement_without_layout_whitespace"])
        self.assertEqual(self.report["legal_applicability"], "unverified")

    def test_lean_rejects_wrong_offset_and_different_address_in_an_exact_sibling(self):
        proof, ids = generate(self.report)
        self.assertEqual(proof, LEAN.read_bytes())
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(manifest["bindings"], ids)
        self.assertEqual(manifest["report_sha256"], sha256(self.retained).hexdigest())
        self.assertEqual(manifest["lean_sha256"], sha256(proof).hexdigest())
        valid, log = check(LEAN, ids, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, log)
        offset, wrong_address = (deepcopy(self.report) for _ in range(2))
        offset["sources"][0]["site"]["span"][0] += 1
        wrong_address["target"]["exact_siblings"][0]["article"][3]["address"] = ["5"]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "WrongResidentRegister.lean"
            for altered in (offset, wrong_address):
                payload, ids = generate(altered)
                path.write_bytes(payload)
                valid, log = check(path, ids, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid, log)
                self.assertIn("rfl", log)

    @unittest.skipUnless(os.environ.get("JPLAW_PUBLICATION_INTEGRATION") == "1", "requires pinned publication and API caches")
    def test_raw_replay_rejects_changed_exemption_even_with_preserved_reference(self):
        self.assertEqual(json_bytes(evaluate(Path("data"), offline=True)), self.retained)
        row = self.report["sources"][1]
        source = row["exact_source"]["revision"]
        _, raw = read_history_body(Path("data"), source)
        doc = ET.fromstring(raw)
        target, = [el for el in doc.iter("Sentence") if el.text == row["site"]["text"]]
        target.text = target.text.replace("この限りでない", "この限りとする")
        start, stop = row["site"]["span"]
        self.assertEqual(target.text[start:stop], row["site"]["quote"])
        with self.assertRaisesRegex(ValueError, "exemption context differs"):
            referenced_sentence(ET.tostring(doc, encoding="utf-8"), source, SOURCE_SPECS[source.split("_", 1)[0]])


if __name__ == "__main__":
    unittest.main()
