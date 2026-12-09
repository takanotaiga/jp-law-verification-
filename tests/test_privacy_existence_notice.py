import copy
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from jplaw.privacy_existence_notice import FORMS, NAMESPACE, SENTENCE, check_pair, generate, run
from jplaw.prove import check
from jplaw.source import digest, json_bytes


REPORT = Path("evidence/privacy-existence-notice.json")
CERTIFICATES = Path("evidence/cases/PrivacyExistenceNoticeCertificates.lean")
MANIFEST = Path("evidence/privacy-existence-notice-certificates.json")


class PrivacyExistenceNoticeTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_raw_census_keeps_the_three_legal_objects_distinct(self):
        self.assertEqual(self.report["corpus"]["matching_sentence_count"], 3)
        self.assertEqual({r["object"] for r in self.report["corpus"]["reviewed_pairs"]},
                         {"行政文書", "法人文書", "保有個人情報"})
        self.assertEqual(self.report["case"]["notice_article"], "82")
        self.assertEqual(self.report["official_guidance"]["handling_guide"]["passages"]["uniform_even_if_absent"]["pdf_page"], 228)

    def test_rejects_removal_of_notice_or_of_disclosure_threshold(self):
        current = self.report["privacy"]["articles"]
        identity = FORMS["415AC0000000057"]
        self.assertEqual(check_pair(current, *identity), self.report["case"])
        for article, para, old, new in (
            ("81", 1, "不開示情報を開示することとなるときは", "不開示情報を開示することとならないときは"),
            ("82", 2, "前条の規定により開示請求を拒否するとき、及び", ""),
        ):
            amended = copy.deepcopy(current)
            sentences = amended[article]["sentence_rows"]
            path = f"Paragraph[{para}]/{SENTENCE}"
            self.assertIn(old, sentences[path])
            sentences[path] = sentences[path].replace(old, new, 1)
            with self.assertRaises(ValueError):
                check_pair(amended, *identity)

    def test_kernel_rejects_existence_leak_and_missing_written_form(self):
        raw, bindings = generate(self.report)
        self.assertEqual(CERTIFICATES.read_bytes(), raw)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(manifest["report_sha256"], digest(REPORT))
        self.assertEqual(manifest["bindings"], bindings)
        valid, output = check(CERTIFICATES, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, output)
        with TemporaryDirectory() as directory:
            target = Path(directory) / "Edited.lean"
            for old, new in (
                ("some ⟨81, category, explanation, none⟩", "some ⟨81, category, explanation, some _present⟩"),
                ("⟨.nonDisclosure, true, some ⟨81", "⟨.nonDisclosure, false, some ⟨81"),
            ):
                changed = raw.replace(old.encode(), new.encode(), 1)
                self.assertNotEqual(raw, changed)
                target.write_bytes(changed)
                valid, output = check(target, bindings, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid, output)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires pinned e-Gov and PPC materials")
    def test_full_source_replay(self):
        with sqlite3.connect("file:data/law.db?mode=ro", uri=True) as db:
            actual = run(Path("data"), db, offline=True)
        self.assertEqual(REPORT.read_bytes(), json_bytes(actual))
