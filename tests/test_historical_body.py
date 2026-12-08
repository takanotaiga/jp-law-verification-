from copy import deepcopy
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from jplaw.audit import independent
from jplaw.cite import Edition
from jplaw.crossref_asof_audit import main_unit_paths
from jplaw.edition_bridges import audit as edition_audit, target_lookup
from jplaw.historical_body import NAMESPACE, audit, generate, json_counts
from jplaw.index import parse
from jplaw.prove import check, shard_source


def load(path):
    return json.loads(Path(path).read_bytes())


class HistoricalBodyTests(unittest.TestCase):
    def test_proof_generation_rejects_an_unavailable_target_body(self):
        scope = "/Law[1]/LawBody[1]/MainProvision[1]"
        revision = "325AC0000000226_20170401_427AC0000000047"
        evidence = {"claim": ["absent", [scope, "1"]], "target_revision": revision, "target_scope": scope}
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE TABLE node(revision, path, scope, kind, num, quoted)")
            db.execute("INSERT INTO node VALUES (?, ?, ?, 'MainProvision', '', 0)", (revision, scope, scope))
            with self.assertRaisesRegex(ValueError, "Cannot certify absence"):
                shard_source(db, [("citation", revision, "/source", evidence)])

    def test_empty_main_is_not_article_absence(self):
        revision = "325AC0000000226_20170401_427AC0000000047"
        for body, expected in [
            ("", False),
            ("<Chapter Num='1'/>", False),
            ("<Paragraph Num='1'><ParagraphSentence><Sentence>本文</Sentence></ParagraphSentence></Paragraph>", True),
            ("<Article Num='1' Delete='true'/>", True),
        ]:
            text = (f"<Law Era='Showa' Year='25' Num='226' LawType='Act'><LawNum>昭和二十五年法律第二百二十六号</LawNum>"
                    f"<LawBody><LawTitle>地方税法</LawTitle><MainProvision>{body}</MainProvision>"
                    f"<SupplProvision><Article Num='1'/></SupplProvision></LawBody></Law>").encode()
            with self.subTest(body=body):
                _, indexed, _ = parse(text, revision, "bulk", "example.xml", {})
                edition = Edition(row[1:] for row in indexed)
                self.assertEqual(edition.main_available, expected)
                _, nodes, sentences = independent(text)
                self.assertEqual(bool(main_unit_paths(nodes)), expected)
                lookup = target_lookup(nodes, sentences, ["1", "1", "14"], expected)
                self.assertEqual(lookup["status"], "address-not-active" if expected else "main-provision-unavailable")

    def test_same_day_availability_proof_rejects_a_changed_date(self):
        report = load("evidence/historical-body-availability.json")
        source, bindings = generate(report)
        published = Path("evidence/cases/HistoricalBodyCertificates.lean")
        self.assertEqual(source, published.read_bytes())
        ok, log = check(published, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(ok, log)
        changed = source.decode().replace(", 20170401, 0, 0⟩", ", 20170402, 0, 0⟩", 1)
        self.assertNotEqual(changed.encode(), source)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "DifferentDay.lean"
            path.write_text(changed, encoding="utf-8")
            ok, log = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(ok, log)
            self.assertIn("type mismatch", log)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived historical responses")
class OfficialHistoricalBodyTests(unittest.TestCase):
    def test_census_and_same_day_local_tax_control(self):
        root = Path("data")
        ndl = load("evidence/historical-ndl-index-gaps.json")
        gap = load("evidence/historical-egov-edition-gaps.json")
        bridge = load("evidence/historical-earliest-edition-bridges.json")
        reconstructed = edition_audit(root, ndl, gap, offline=True)
        self.assertEqual(reconstructed, {key: value for key, value in bridge.items() if key != "inputs"})
        self.assertEqual(reconstructed["comparison_statuses"],
                         {"address-present": 74, "main-provision-unavailable": 7})

        published = load("evidence/historical-body-availability.json")
        result = audit(root, bridge, offline=True)
        self.assertEqual(result, {key: value for key, value in published.items() if key != "bridge_sha256"})
        finding, = result["findings"]
        self.assertEqual(finding["asof"]["revision"], "325AC0000000226_20170401_429AC0000000002")
        blanks = [row for row in finding["observations"].values() if not row["xml"]["main_units"]]
        self.assertEqual(len(blanks), 7)
        blank, *_ = blanks
        file = load(root / blank["json"]["archive"])
        wrong = deepcopy(file)
        wrong["revision_info"]["law_revision_id"] = finding["asof"]["revision"]
        with self.assertRaisesRegex(ValueError, "JSON edition identity mismatch"):
            json_counts(wrong, finding["law"], blank["revision"], finding["date"])

        changed = deepcopy(gap)
        changed["groups"][0]["references"].pop()
        with self.assertRaisesRegex(ValueError, "Incomplete citation inventory"):
            edition_audit(root, ndl, changed, offline=True)
