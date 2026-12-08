from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.facility_text import NAMESPACE, evaluate, generate, potential_markers, text_as_of
from jplaw.prove import check
from jplaw.source import json_bytes


HISTORY = Path("evidence/local-government-history.json")
PHASES = Path("evidence/local-government-phased-amendment.json")
REVIEW = Path("research/local-government-facility-text.json")
REPORT = Path("evidence/local-government-facility-text.json")
PROOFS = Path("evidence/cases/FacilityTextCertificates.lean")
MANIFEST = Path("evidence/local-government-facility-text-certificates.json")


def read(path):
    return json.loads(path.read_bytes())


class FacilityTextTests(unittest.TestCase):
    def test_verified_boundaries_and_successive_edits(self):
        local, prefectural = read(REPORT)["items"]
        self.assertIn("託児所、養老院、慈善院、少年教護施設", text_as_of(local, "1952-08-31"))
        self.assertIn("保育所、養護施設、教護院等の児童福祉施設", text_as_of(local, "1952-09-01"))
        for item in (local, prefectural):
            self.assertIn("養老施設", text_as_of(item, "1963-07-31"))
            self.assertNotIn("養老施設", text_as_of(item, "1963-08-01"))
            self.assertIn("老人ホーム", text_as_of(item, "1963-08-01"))
        self.assertIsNone(text_as_of(prefectural, "1956-08-31"))
        self.assertIn("養老施設", text_as_of(prefectural, "1956-09-01"))
        for item in (local, prefectural):
            march = text_as_of(item, "1964-03-31")
            april = text_as_of(item, "1964-04-01")
            self.assertIn("営造物", march)
            self.assertIn("老人ホーム", march)
            self.assertEqual(april, march.replace("営造物", "施設"))
            self.assertNotIn("養老施設", april)

    def test_ranges_and_whole_law_changes_enter_the_scope_review(self):
        snippets = [
            {"text": "第一条から第三条までを削る。"},
            {"text": "本則中「内閣総理大臣」を「自治大臣」に改める。"},
            {"text": "第二条第三項第六号中「営造物」を「施設」に改める。"},
            {"text": "第二百一条から第二百三条までを削る。"},
        ]
        self.assertEqual(list(potential_markers(snippets)), snippets[:3])

    def test_manifest_and_kernel_reject_dropped_operations_or_changed_calendar(self):
        report = read(REPORT)
        data, bindings = generate(report)
        manifest = read(MANIFEST)
        self.assertEqual(data, PROOFS.read_bytes())
        self.assertEqual(bindings, manifest["bindings"])
        self.assertEqual(sha256(REPORT.read_bytes()).hexdigest(), manifest["report_sha256"])
        self.assertEqual(sha256(data).hexdigest(), manifest["lean_sha256"])
        for path, digest in manifest["kernel_inputs"].items():
            self.assertEqual(sha256(Path(path).read_bytes()).hexdigest(), digest)
        valid, log = check(PROOFS, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, log)
        for kind in ("omitted-statute", "omitted-substitution", "wrong-month", "disagreeing-witness", "late-replacement"):
            changed = deepcopy(report)
            if kind == "omitted-statute":
                changed["reviewed_publications"].pop("0000054981")
            elif kind == "omitted-substitution":
                changed["items"][0]["changes"].pop()
            elif kind == "wrong-month":
                changed["items"][1]["baseline"]["window"]["latest"] = "1956-10-01"
            elif kind == "disagreeing-witness":
                date = changed["commencement_sources"]["0000054981"]["corroborated_general"]
                date["comparison"]["companion_day"] = "1963-08-02"
            else:
                item = changed["items"][0]
                next(row for row in item["checkpoints"] if row["day"] == "1963-08-01")["text"] = item["baseline"]["text"]
            lean, names = generate(changed)
            with self.subTest(kind=kind), TemporaryDirectory() as directory:
                file = Path(directory) / "Mutation.lean"
                file.write_bytes(lean)
                passed, diagnostic = check(file, names, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(passed, diagnostic)
                self.assertIn("error:", diagnostic)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires the archived enactments and e-Gov witness")
class OfficialFacilityTextTests(unittest.TestCase):
    def test_reconstruct_full_items_from_archived_enactments(self):
        actual = evaluate(Path("data"), read(HISTORY), read(PHASES), read(REVIEW), offline=True)
        saved = {k: v for k, v in read(REPORT).items() if k != "inputs"}
        self.assertEqual(json_bytes(actual), json_bytes(saved))
        self.assertEqual(actual["counts"]["reviewed_publications"], 68)
        self.assertEqual(actual["counts"]["replayed_item_changes"], 6)
        self.assertEqual(actual["counts"]["reconstructed_checkpoints"], 22)
        self.assertEqual(actual["unverified_commencement"], [])
        local, prefecture = actual["items"]
        self.assertIn("託児所、養老院、慈善院、少年教護施設", local["baseline"]["text"])
        self.assertEqual(prefecture["baseline"]["window"]["earliest"], "1956-09-01")
        self.assertIn("児童福祉施設、老人ホーム等の老人福祉施設", local["checkpoints"][-1]["text"])
        self.assertIn("授産施設、老人ホームその他の社会福祉施設", prefecture["checkpoints"][-1]["text"])

    def test_reject_missing_scope_or_global_check(self):
        original = read(REVIEW)
        for mode in ("missing-enactment", "missing-secondary-amendment", "missing-global-check"):
            review = deepcopy(original)
            if mode == "missing-enactment":
                review["scope_reviews"].pop()
            elif mode == "missing-secondary-amendment":
                next(row for row in review["scope_reviews"] if row["id"] == "0000042525")["spans"].pop()
            else:
                review["global_reviews"] = []
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                evaluate(Path("data"), read(HISTORY), read(PHASES), review, offline=True)

    def test_reject_misbound_judgment_and_notice(self):
        for mode, key, value, error in (
            ("earlier_change", "court", {"page": 10}, "dated finding"),
            ("earlier_change", None, {"new_article": "CA00090"}, "original Act's insertion"),
            ("elderly_change", "notice", {"anchor": "e000000013"}, "ministry notice"),
        ):
            review = read(REVIEW)
            witness = review[mode]["witnessed_general"]
            (witness[key] if key else witness).update(value)
            with self.subTest(mode=mode, key=key), self.assertRaisesRegex(ValueError, error):
                evaluate(Path("data"), read(HISTORY), read(PHASES), review, offline=True)
