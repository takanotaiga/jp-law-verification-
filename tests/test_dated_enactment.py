from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.dated_enactment import NAMESPACE, audit, generate, operation, replay, text_matrix
from jplaw.prove import check


REPORT = Path("evidence/historical-trust-and-corporations-replay.json")
CERTIFICATES = Path("evidence/cases/DatedAmendmentCertificates.lean")


def load(path):
    return json.loads(Path(path).read_bytes())


class DatedEnactmentTests(unittest.TestCase):
    def test_scope_changes_addresses_only_on_effective_date(self):
        report = load(REPORT)
        trust = next(law for law in report["laws"] if law["law"] == "418AC0000000108")
        article = next(row for row in trust["articles"] if row["article"] == 104)
        before = text_matrix(article["original"])
        operations = article["operations"]
        old = replay(before, operations, "2015-04-30")
        new = replay(before, operations, "2015-05-01")
        self.assertEqual(len(old), 12)
        self.assertEqual(len(new), 13)
        self.assertEqual(old[:8], new[:8])
        self.assertEqual(old[8:], new[9:])
        self.assertIn("公正な価格", new[8][0])
        inserted = operations[-1]
        with self.assertRaisesRegex(ValueError, "paragraph inventory"):
            replay(before, [*operations[:-1], {**inserted, "old_last": 11}], "2015-05-01")

    def test_renumber_parser_rejects_a_gap_or_wrong_inserted_label(self):
        source = [
            ("CA00145", "第百四条中第十二項を第十三項とし、第九項から第十一項までを一項ずつ繰り下げ、第八項の次に次の一項を加える。"),
            ("CA00146", "９　受託者は、受益権の価格の決定があるまでは、受益者に対し、当該受託者が公正な価格と認める額を支払うことができる。"),
        ]
        rule = operation(source, {104}, "2015-05-01")
        self.assertEqual((rule["kind"], rule["paragraph"], rule["old_last"]), ("insert-after", 8, 12))
        for change in ([("CA00145", source[0][1].replace("第九項", "第十項")), source[1]],
                       [source[0], ("CA00146", source[1][1].replace("９　", "８　"))]):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "Inconsistent renumbering"):
                operation(change, {104}, "2015-05-01")

    def test_lean_replay_rejects_a_shifted_amendment_date(self):
        report = load(REPORT)
        source, bindings = generate(report)
        self.assertEqual(CERTIFICATES.read_bytes(), source)
        ok, log = check(CERTIFICATES, bindings, namespace=NAMESPACE, axiom_free=True)
        self.assertTrue(ok, log)
        changed = source.decode().replace("⟨20150501, .insertAfter", "⟨20150502, .insertAfter")
        self.assertNotEqual(changed.encode(), source)
        with TemporaryDirectory() as folder:
            output = Path(folder) / "WrongDate.lean"
            output.write_text(changed, encoding="utf-8")
            ok, log = check(output, bindings, namespace=NAMESPACE, axiom_free=True)
            self.assertFalse(ok, log)
            self.assertIn("type mismatch", log)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived official publications")
class OfficialDatedEnactmentTests(unittest.TestCase):
    def test_recovered_laws_and_approved_amendment_pdf(self):
        review = load("research/trust-and-corporations-replay.json")
        ndl = load("evidence/historical-ndl-index-gaps.json")
        recorded = load(REPORT)
        result = audit(Path("data"), review, ndl, offline=True)
        self.assertEqual(json.loads(json.dumps(result)),
                         {key: value for key, value in recorded.items() if key != "inputs"})
        self.assertEqual(sum(len(law["results"]) for law in result["laws"]), 4)
        self.assertEqual(sum(len(a["comparison"]) for law in result["laws"] for a in law["articles"]), 41)
        trust = next(law for law in result["laws"] if law["law"] == "418AC0000000108")
        correction = trust["bill_correction"]
        self.assertIn("当分の間", correction["original"][2])
        self.assertIn("別に法律で定める日", correction["amended"][2])
        self.assertEqual(len(correction["amended"]), 4)

        changed = deepcopy(review)
        trust_review = next(law for law in changed["laws"] if law["law"] == "418AC0000000108")
        trust_review["bill_correction"]["pdf"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "Parliamentary source hash differs"):
            audit(Path("data"), changed, ndl, offline=True)
