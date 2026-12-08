from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.legacy_citation_comparison import NAMESPACE, capture_window, evaluate, generate
from jplaw.legacy_civil_preservation import NAMESPACE as CIVIL_NAMESPACE, evaluate as civil_replay, generate as civil_proofs
from jplaw.legacy_egov import captures
from jplaw.legacy_location import address_fields, statute_path
from jplaw.prove import check
from jplaw.source import json_bytes


EVIDENCE = Path("evidence")
BROAD = EVIDENCE / "legacy-citation-comparison.json"
CIVIL = EVIDENCE / "historical-civil-preservation-html-replay.json"
BROAD_PROOF = EVIDENCE / "cases/LegacyCitationComparisonCertificates.lean"
CIVIL_PROOF = EVIDENCE / "cases/CivilPreservationLegacyCertificates.lean"


def read(path):
    return json.loads(path.read_bytes())


class LegacyCitationComparisonTests(unittest.TestCase):
    def test_recorded_scope_keeps_transport_and_statutory_date_separate(self):
        report = read(BROAD)
        self.assertEqual(report["counts"]["citation_targets"], 28)
        self.assertEqual(report["counts"]["capture_observations"], 53)
        self.assertEqual(report["counts"]["comparison_status"],
                         {"bracketing-displays-agree": 19, "bracketing-displays-differ": 1, "one-sided": 8})
        self.assertEqual(report["counts"]["target_display_status"]["missing-statute-heading"], 5)
        self.assertEqual(sum(
            bool(capture["source"].get("retained_response"))
            for row in report["comparisons"] for capture in row["observations"]), 5)
        differ, = [row for row in report["comparisons"] if row["status"] == "bracketing-displays-differ"]
        self.assertEqual(differ["law"], "401AC0000000091")
        self.assertTrue(all(row["citation_date_text"] == "unverified" for row in report["comparisons"]))
        generic = [o["projection"] for row in report["comparisons"] for o in row["observations"]
                   if o["projection"].get("html_title") == "索引検索結果画面"]
        self.assertTrue(any(item["printed_title"] == "民事執行法" and item["status"] == "observed" for item in generic))

    def test_certificate_replay_and_changed_bracketing(self):
        report = read(BROAD)
        source, names = generate(report)
        proof = read(EVIDENCE / "legacy-citation-comparison-certificates.json")
        self.assertEqual(source, BROAD_PROOF.read_bytes())
        self.assertEqual(names, proof["bindings"])
        self.assertEqual(sha256(source).hexdigest(), proof["lean_sha256"])
        self.assertEqual(sha256(BROAD.read_bytes()).hexdigest(), proof["report_sha256"])
        valid, log = check(BROAD_PROOF, names, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, log)
        bad = deepcopy(report)
        row = next(row for row in bad["comparisons"] if row["status"] == "bracketing-displays-differ")
        row["status"] = "bracketing-displays-agree"
        code, names = generate(bad)
        with TemporaryDirectory() as directory:
            variant = Path(directory) / "Changed.lean"
            variant.write_bytes(code)
            passed, log = check(variant, names, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(passed, log)

    def test_legacy_coordinates_keep_suffixes_and_ignore_supplements(self):
        self.assertEqual(statute_path("140AC0000000045"), "/htmldata/M40/M40HO045.html")
        self.assertEqual(statute_path("326AC0100000198"), "/htmldata/S26/S26HO198.html")
        for row in read(BROAD)["comparisons"]:
            for capture in row["observations"]:
                p = capture["projection"]
                if p["status"] == "observed":
                    fields = address_fields(p["article_anchor"])
                    self.assertEqual(fields, (row["citation"]["address"][0], "1", ""))
                    self.assertIsNone(address_fields("5" + p["article_anchor"][1:]))

    def test_civil_case_proofs_reject_late_commencement_or_changed_scope(self):
        report = read(CIVIL)
        data, names = civil_proofs(report)
        self.assertEqual(data, CIVIL_PROOF.read_bytes())
        proof = read(EVIDENCE / "historical-civil-preservation-html-certificates.json")
        self.assertEqual(names, proof["bindings"])
        self.assertEqual(sha256(CIVIL.read_bytes()).hexdigest(), proof["report_sha256"])
        self.assertEqual(sha256(data).hexdigest(), proof["lean_sha256"])
        for path, digest in proof["kernel_inputs"].items():
            self.assertEqual(sha256(Path(path).read_bytes()).hexdigest(), digest)
        valid, log = check(CIVIL_PROOF, names, axiom_free=True, namespace=CIVIL_NAMESPACE)
        self.assertTrue(valid, log)
        self.assertEqual(report["date"]["date"], "2008-12-01")
        self.assertIn("外国法人にあっては、各事務所の所在地", report["text"])
        self.assertEqual(report["legal_applicability"], "unverified")
        for section, key, value in (("date", "date", "2009-02-01"),
                                    ("parallel_change", "operated_article", "56")):
            changed = deepcopy(report)
            changed[section][key] = value
            data, names = civil_proofs(changed)
            with self.subTest(section=section), TemporaryDirectory() as directory:
                variant = Path(directory) / "Changed.lean"
                variant.write_bytes(data)
                passed, log = check(variant, names, axiom_free=True, namespace=CIVIL_NAMESPACE)
                self.assertFalse(passed, log)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived e-Gov and enactment source files")
class OfficialLegacyCitationComparisonTests(unittest.TestCase):
    def test_real_sources_replay_all_attempted_addresses_and_civil_date(self):
        ndl = read(EVIDENCE / "historical-ndl-index-gaps.json")
        sources = read(Path("research/legacy-citation-comparison.json"))
        actual = evaluate(Path("data"), ndl, sources, offline=True, workers=2)
        saved = {k: v for k, v in read(BROAD).items() if k != "inputs"}
        self.assertEqual(json_bytes(actual), json_bytes(saved))
        spec = read(Path("research/legacy-civil-preservation.json"))
        result = civil_replay(Path("data"), actual, spec, offline=True)
        self.assertEqual(json_bytes(result), json_bytes({k: v for k, v in read(CIVIL).items() if k != "inputs"}))

    def test_reject_unchecked_additional_precommencement_act(self):
        broad = read(BROAD)
        case = next(r for r in broad["comparisons"] if r["law"] == "401AC0000000091")
        case["catalogue"]["promulgated_in_bracket_or_undated"].append({"promulgated": "2008-12-30"})
        with self.assertRaisesRegex(ValueError, "catalogue and the two legacy brackets"):
            civil_replay(Path("data"), broad, read(Path("research/legacy-civil-preservation.json")), offline=True)

    def test_retained_capture_is_rebuilt_only_when_both_digests_match(self):
        recipe = read(Path("research/legacy-citation-comparison.json"))
        spec = next(row for row in recipe if any("retained_html" in c for c in row["captures"]))
        selected = next(c for c in spec["captures"] if "retained_html" in c)
        row = next(r for r in read(BROAD)["comparisons"] if r["law"] == spec["law"]
                   and r["citation"]["asof"] == spec["day"])
        source = next(c["source"] for c in row["observations"] if c["source"]["timestamp"] == selected["timestamp"])
        with TemporaryDirectory() as directory:
            root = Path(directory)
            index = root / source["cdx_archive"]
            index.parent.mkdir(parents=True)
            index.write_bytes((Path("data") / source["cdx_archive"]).read_bytes())
            window = {**capture_window(spec["day"]), "captures": [selected]}
            raw, origin = next(captures(root, statute_path(spec["law"]), window, offline=True))
            self.assertEqual(raw, selected["retained_html"].encode("ascii"))
            self.assertTrue(origin["retained_response"])
            selected["retained_html"] += " "
            with self.assertRaisesRegex(ValueError, "digest differs"):
                next(captures(root, statute_path(spec["law"]), window, offline=True))
