from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.amendment_calendar import NAMESPACE, align_extract, evaluate, generate, parse_shift
from jplaw.prove import check
from jplaw.source import json_bytes


HISTORY = Path("evidence/local-government-history.json")
EARLIER = Path("evidence/local-government-early-commencement.json")
REVIEW = Path("research/local-government-amendment-calendar.json")
REPORT = Path("evidence/local-government-amendment-calendar.json")
PROOFS = Path("evidence/cases/AmendmentCalendarCertificates.lean")
MANIFEST = Path("evidence/local-government-amendment-calendar-certificates.json")


def read(path):
    return json.loads(path.read_bytes())


class AmendmentCalendarTests(unittest.TestCase):
    def test_conflicting_renumbering_is_rejected(self):
        text = "附則第十七条を附則第十八条とし、附則第九条から附則第十六条までを一条ずつ繰り下げ、附則第八条の次に次の一条を加える。"
        self.assertEqual(parse_shift(text), {"first": 9, "last": 17, "step": 1})
        for changed in (text.replace("第十八条", "第十九条"), text.replace("第十六条", "第十五条"),
                        text.replace("第八条", "第七条")):
            with self.assertRaisesRegex(ValueError, "shift and inserted position disagree"):
                parse_shift(changed)

    def test_abridgment_rejects_missing_neighbors_and_mismatched_text(self):
        row = read(REPORT)["retroactive_amendments"][0]
        extract = row["extracted_editions"][0]["paragraphs"]
        model = row["paragraph_alignment"]
        original = {item[0] + 2: item[1] for item in extract[1:]}
        original[8] = row["later_amendment_start"]["text"]
        self.assertEqual(align_extract(original, extract, 8, 6), (2, model["matching_present_paragraphs"]))
        for candidate in (extract[:-2] + extract[-1:], [*extract[:-1], [extract[-1][0], "別の規定"]]):
            with self.assertRaises(ValueError):
                align_extract(original, candidate, 8, 6)

    def test_manifest_and_kernel_reject_temporal_coordinate_and_text_mutations(self):
        report = read(REPORT)
        certificates, bindings = generate(report)
        manifest = read(MANIFEST)
        self.assertEqual(certificates, PROOFS.read_bytes())
        self.assertEqual(bindings, manifest["bindings"])
        self.assertEqual(sha256(REPORT.read_bytes()).hexdigest(), manifest["report_sha256"])
        self.assertEqual(sha256(certificates).hexdigest(), manifest["lean_sha256"])
        for path, expected in manifest["kernel_inputs"].items():
            self.assertEqual(sha256(Path(path).read_bytes()).hexdigest(), expected)
        ok, log = check(PROOFS, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(ok, log)
        for kind in ("moved-clause", "wrong-year", "retrospective-clock", "missing-replacement"):
            changed = deepcopy(report)
            election = changed["chronological_amendments"]
            retro = changed["retroactive_amendments"][0]
            if kind == "moved-clause":
                election["0000079798"]["position"]["projected"] += 1
            elif kind == "wrong-year":
                election["0000079800"]["calendar"]["general_window"]["latest"] = "1996-01-01"
            elif kind == "retrospective-clock":
                retro["later_application"] = retro["later_general_commencement"]
            else:
                replacement = retro["text_replacements"][0]
                replacement["after_operation"] = replacement["as_promulgated"]["text"]
            mutated, names = generate(changed)
            with self.subTest(kind=kind), TemporaryDirectory() as directory:
                file = Path(directory) / "CalendarMutation.lean"
                file.write_bytes(mutated)
                success, diagnostics = check(file, names, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(success, diagnostics)
                self.assertIn("error:", diagnostics)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived official publications")
class OfficialAmendmentCalendarTests(unittest.TestCase):
    def test_source_replay(self):
        actual = evaluate(Path("data"), read(HISTORY), read(EARLIER), read(REVIEW), offline=True)
        saved = {k: v for k, v in read(REPORT).items() if k != "inputs"}
        self.assertEqual(json_bytes(actual), json_bytes(saved))
        self.assertEqual(len(actual["priority_ids"]), 31)
        self.assertEqual(len(actual["priority_with_new_evidence"]), 5)
        first, second = (actual["chronological_amendments"][key] for key in ("0000079798", "0000079800"))
        self.assertEqual((first["position"]["promulgated"], first["position"]["projected"]), (9, 10))
        self.assertEqual((second["position"]["promulgated"], second["position"]["projected"]), (10, 11))
        self.assertEqual(first["window"]["earliest"], "1994-12-25")
        self.assertEqual(second["window"]["earliest"], "1995-01-01")
        retro, = actual["retroactive_amendments"]
        self.assertEqual((retro["later_application"], retro["linked_commencement"]), ("1950-04-30", "1950-05-01"))
        self.assertEqual([item["article"] for item in retro["text_replacements"]], [128, 144])
        self.assertFalse(retro["paragraph_alignment"]["extract_ref_present"])

    def test_source_bindings_reject_mismatched_edits_and_gazette_transcription(self):
        original = read(REVIEW)
        for kind in ("cycle", "wrong-hash", "contradictory-transcription"):
            review = deepcopy(original)
            if kind == "cycle":
                first = review["chronological_amendments"][0]
                first["calendar_source"] = first["original"]
            elif kind == "wrong-hash":
                review["chronological_amendments"][0]["schedule_sha256"] = "0" * 64
            else:
                review["retroactive_amendments"][0]["gazette_pages"][0]["transcription"] += "未照合"
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                evaluate(Path("data"), read(HISTORY), read(EARLIER), review, offline=True)
