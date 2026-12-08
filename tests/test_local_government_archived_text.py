from copy import deepcopy
from hashlib import sha256
from html import unescape
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

from jplaw.legacy_egov import captures
from jplaw.local_government_archived_text import FIRST_PARAGRAPH, NAMESPACE, evaluate, generate
from jplaw.prove import check
from jplaw.source import json_bytes


EVIDENCE = Path("evidence")
REPORT = EVIDENCE / "local-government-archived-text.json"
MANIFEST = EVIDENCE / "local-government-archived-text-certificates.json"
PROOFS = EVIDENCE / "cases/LocalGovernmentArchivedTextCertificates.lean"
REVIEW = Path("research/local-government-archived-text.json")


def read(path):
    return json.loads(path.read_bytes())


class LocalGovernmentArchivedTextTests(unittest.TestCase):
    def test_capture_date_can_postdate_an_omitted_amendment(self):
        report = read(REPORT)
        self.assertEqual(len(report["captures"]), 7)
        self.assertEqual(len({row["source"]["sha256"] for row in report["captures"].values()}), 5)
        self.assertEqual(
            [(row["capture_day_jst"], row["item"], row["enacted_date"], row["printed_as_uncommenced"])
             for row in report["omission_observations"]],
            [("2015-04-02", "8_2", "2015-04-01", True), ("2015-04-02", "9_2", "2015-04-01", True)],
        )
        self.assertEqual(report["deferred_insertion"]["date"], "2018-04-01")
        self.assertEqual({row["text"] for row in report["deferred_insertion"]["earlier_address_uses"].values()},
                         {"精神保健及び精神障害者の福祉に関する事務"})
        self.assertEqual({row["date_text_status"] for row in report["comparisons"]}, {"unverified"})
        self.assertEqual(len(report["modern_comparators"]), 4)

    def test_kernel_rejects_missing_insertion_wrong_date_or_order(self):
        report = read(REPORT)
        lean, bindings = generate(report)
        manifest = read(MANIFEST)
        self.assertEqual(lean, PROOFS.read_bytes())
        self.assertEqual(bindings, manifest["bindings"])
        self.assertEqual(sha256(lean).hexdigest(), manifest["lean_sha256"])
        self.assertEqual(sha256(REPORT.read_bytes()).hexdigest(), manifest["report_sha256"])
        for path, digest in manifest["kernel_inputs"].items():
            self.assertEqual(sha256(Path(path).read_bytes()).hexdigest(), digest)
        passed, diagnostic = check(PROOFS, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(passed, diagnostic)
        for mutation in ("omit", "late", "wrong-predecessor", "observed-present"):
            altered = deepcopy(report)
            insertions = altered["reviewed_insertions"]
            if mutation == "omit":
                insertions.pop()
                altered["omission_observations"].pop()
            elif mutation == "late":
                insertions[0]["clause_date"] = "2015-04-03"
            elif mutation == "wrong-predecessor":
                insertions[1]["predecessor"] = "8"
            else:
                altered["captures"]["20150402090035"]["authority"]["items"].insert(
                    11, {"item": "8_2", "text": insertions[0]["inserted_text"]})
            mutated, names = generate(altered)
            with self.subTest(mutation=mutation), TemporaryDirectory() as directory:
                path = Path(directory) / "Mutation.lean"
                path.write_bytes(mutated)
                passed, diagnostic = check(path, names, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(passed, diagnostic)
                self.assertIn("error:", diagnostic)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires the captured legacy e-Gov source bytes")
class OfficialLocalGovernmentArchivedTextTests(unittest.TestCase):
    def test_replay_and_compare_full_item_lists_with_independent_lexical_projection(self):
        actual = evaluate(Path("data"), *(read(EVIDENCE / f"local-government-{name}.json")
                                          for name in ("history", "definition", "transition")),
                          read(REVIEW), offline=True)
        saved = {key: value for key, value in read(REPORT).items() if key != "inputs"}
        self.assertEqual(json_bytes(saved), json_bytes(actual))
        for timestamp, capture in actual["captures"].items():
            raw = (Path("data") / capture["source"]["archive"]).read_bytes().decode("cp932")
            start = raw.index(f'<A NAME="{FIRST_PARAGRAPH}"></A>')
            stop = raw.index('<DIV class="item"><B><A NAME=', start)
            lexical = re.findall(r'<DIV class="number"><B><A NAME="([0-9]+)">([^<]*)</A>\s*</B>\s*([^<]*)</DIV>',
                                 raw[start:stop])
            with self.subTest(timestamp=timestamp):
                self.assertEqual([(anchor, unescape(text).strip()) for anchor, _label, text in lexical],
                                 [(row["anchor"], row["text"]) for row in capture["authority"]["items"]])

    def test_reject_digest_or_catalogue_origin_substitution(self):
        recipe = read(REVIEW)
        first = recipe["windows"][0]
        snapshot = read(REPORT)["captures"]["20100304141703"]["source"]
        with TemporaryDirectory() as directory:
            root = Path(directory)
            index = root / snapshot["cdx_archive"]
            archive = root / snapshot["archive"]
            index.parent.mkdir(parents=True)
            rows = read(Path("data") / snapshot["cdx_archive"])
            index.write_bytes(json_bytes(rows))
            archive.write_bytes((Path("data") / snapshot["archive"]).read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "digest differs"):
                next(captures(root, recipe["source_path"], first, offline=True))
            amended = deepcopy(rows)
            row = next(row for row in amended[1:] if row[1] == snapshot["timestamp"])
            row[2] += "#anchor"
            index.write_bytes(json_bytes(amended))
            with self.assertRaisesRegex(ValueError, "unique exact-origin"):
                next(captures(root, recipe["source_path"], first, offline=True))
