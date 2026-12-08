from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.archival_citation import NAMESPACE, bind_law, evaluate, generate, image_archive
from jplaw.cite import Titles, citations
from jplaw.prove import check


def load(path):
    return json.loads(Path(path).read_bytes())


class ArchivalCitationTests(unittest.TestCase):
    def test_relative_year_and_continuation_reject_changed_antecedent(self):
        report = load("evidence/historical-gazette-citations.json")
        prior, current, continued = report["citations"][:3]
        text = current["source_sentence"]
        parsed = {cite.start: cite for cite in citations(text, Titles(()))}
        reviewed = load("research/official-gazette-cited-provisions.json")["source"]["sections"][0]["citations"]
        numbered = parsed[current["span"][0]]
        self.assertEqual(bind_law(text, numbered, reviewed[1], current["law_number"], prior),
                         current["binding_span"])
        with self.assertRaisesRegex(ValueError, "Relative year"):
            bind_law(text, numbered, reviewed[1], current["law_number"],
                     {**prior, "law_number": "明治二十七年大蔵省令第十九号"})
        self.assertEqual(bind_law(text, parsed[continued["span"][0]], reviewed[2], current["law_number"], current),
                         continued["binding_span"])
        with self.assertRaisesRegex(ValueError, "Intervening citation text"):
            bind_law(text, parsed[continued["span"][0]], {**reviewed[2], "bridge": "ノ払渡証書"},
                     current["law_number"], current)

    def test_offline_replay_rejects_changed_gazette_bytes(self):
        report = load("evidence/historical-gazette-citations.json")
        key, image = next(iter(report["gazette_images"].items()))
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaisesRegex(ValueError, "Missing archived Gazette"):
                image_archive(root, key, image, offline=True)
            archive = root / image["archive"]
            archive.parent.mkdir(parents=True)
            archive.write_bytes(b"replacement image bytes")
            with self.assertRaisesRegex(ValueError, "Gazette image hash mismatch"):
                image_archive(root, key, image, offline=True)

    def test_published_certificates_replay_and_reject_an_altered_term(self):
        published = Path("evidence/cases/ArchivalCitationCertificates.lean")
        proof_manifest = load("evidence/historical-gazette-certificates.json")
        source, bindings = generate(load("evidence/historical-gazette-citations.json"))
        self.assertEqual(source, published.read_bytes())
        self.assertEqual(bindings, proof_manifest["bindings"])
        self.assertEqual(sha256(source).hexdigest(), proof_manifest["certificate_sha256"])
        ok, output = check(published, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(ok, output)
        changed = source.decode().replace("領收證書", "領收證券", 1)
        self.assertNotEqual(changed.encode(), source)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "Altered.lean"
            path.write_text(changed, encoding="utf-8")
            ok, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(ok, output)
            self.assertIn("type mismatch", output)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived Gazette and e-Gov data")
class OfficialArchivalCitationTests(unittest.TestCase):
    def test_review_replays_against_official_archives_and_rejects_changed_source_binding(self):
        ledger = load("research/official-gazette-cited-provisions.json")
        other = [load(path) for path in ("evidence/historical-ndl-index-gaps.json",
                                        "evidence/historical-repeal-reference-candidates.json",
                                        "research/official-gazette-1922-repeals.json")]
        report = evaluate(Path("data"), ledger, *other, offline=True)
        published = load("evidence/historical-gazette-citations.json")
        self.assertEqual(report, {key: value for key, value in published.items() if key != "input_sha256"})
        self.assertEqual(report["binding_counts"], {"explicit": 3, "same-year": 1, "continuation": 3})
        self.assertEqual(report["transition_xml_matches"], 3)
        changed = deepcopy(ledger)
        changed["source"]["sections"][0]["citations"][0]["start"] += 1
        with self.assertRaisesRegex(ValueError, "Citation inventory differs"):
            evaluate(Path("data"), changed, *other, offline=True)
        changed = deepcopy(ledger)
        changed["targets"]["0000002468"]["transitions"][2]["xml_address"] = [4, 1, 1]
        with self.assertRaisesRegex(ValueError, "Gazette and e-Gov transition texts differ"):
            evaluate(Path("data"), changed, *other, offline=True)
