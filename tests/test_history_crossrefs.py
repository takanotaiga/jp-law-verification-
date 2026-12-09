import json
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.history_crossrefs import iter_source_witnesses, source_witnesses, target_observations, target_result
from jplaw.history_candidate_proof import check_files, proof_files
from jplaw.history_national_exception_index import REPORT as NATIONAL_EXCEPTION_INDEX, build as national_exceptions
from jplaw.history_retained_proof import retained_files
from jplaw.history_text import manifest_checksums, read_history_body
from jplaw.cite import Edition
from jplaw.retained_case_proof import replay
from jplaw.source import digest, json_bytes


class HistoricalCrossReferenceTests(unittest.TestCase):
    def test_every_retained_national_exception_has_an_exact_source_review(self):
        scan = Path("data/history-national-first-retained-target-review/scan.json")
        if not scan.is_file():
            self.skipTest("requires the retained chronological cohort replay")
        raw = scan.read_bytes()
        result = national_exceptions(raw)
        self.assertEqual(json_bytes(result), NATIONAL_EXCEPTION_INDEX.read_bytes())
        self.assertEqual(result["checked_nonpresent_pairs"], 262)
        self.assertEqual(result["edition_statuses"]["body-unavailable"], 89)
        self.assertEqual(result["legal_applicability"], "unverified")

    def test_targets_distinguish_unavailable_body_and_unavailable_main(self):
        revision = "revision"
        address = ["16", "1", "1"]
        self.assertEqual(target_result(revision, address, None, None)["status"], "body-unavailable")
        self.assertEqual(target_result(revision, address, Edition([]), "sha")["status"], "main-provision-unavailable")

    def test_independent_lean_modules_require_every_claim(self):
        identifiers = [digit * 64 for digit in "abc"]
        statements = [f"theorem cert_{name} : True := True.intro\n#print axioms cert_{name}" for name in identifiers]
        with TemporaryDirectory() as temporary:
            shards = proof_files(statements, identifiers, None, Path(temporary), 2)
            self.assertEqual([ids for _, _, ids in shards], [identifiers[:2], identifiers[2:]])
            check_files(shards, verify=False, workers=2)
            path, contents, ids = shards[-1]
            self.assertIn(ids[0].encode(), contents)
            corrupt = (path, contents.replace(b": True := True.intro", b": False := True.intro"), ids)
            with self.assertRaisesRegex(SystemExit, "failed kernel replay"):
                check_files([shards[0], corrupt], verify=False, workers=2)

    def test_published_shard_requires_matching_hash_and_binding(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            identifier = "a" * 64
            statement = f"theorem cert_{identifier} : True := True.intro\n#print axioms cert_{identifier}"
            path, source, ids = proof_files([statement], [identifier], None, directory, 1)[0]
            path.write_bytes(source)
            manifest = directory / "manifest.json"
            record = {"predicate_sha256": digest(Path("JPVerify/HistoricalCitation.lean")),
                      "namespace": "JPVerify.HistoricalCandidateCertificates", "certificates": 1,
                      "certificate_shards": [{"file": path.name, "sha256": sha256(source).hexdigest(), "certificates": 1}],
                      "bindings": {identifier: {}}}
            manifest.write_text(json.dumps(record), encoding="utf-8")
            self.assertEqual(retained_files(manifest, directory), [(path, source, ids)])
            path.write_bytes(source + b"\n")
            with self.assertRaisesRegex(ValueError, "hash differs"):
                retained_files(manifest, directory)
            path.write_bytes(source)
            record["bindings"] = {"b" * 64: {}}
            manifest.write_text(json.dumps(record), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "declared bindings"):
                retained_files(manifest, directory)

    def test_retained_case_rejects_a_fingerprinted_proof_with_an_extra_axiom(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            manifest, report, module = (directory / name for name in ("proof.json", "case.json", "Case.lean"))
            report.write_text("{}", encoding="utf-8")
            identifier = "d" * 64
            prelude = "namespace Case\naxiom importedFact : True\n"
            proof = f"theorem cert_{identifier} : True := {{term}}\n#print axioms cert_{identifier}\nend Case\n"

            def publish(term):
                module.write_text(prelude + proof.format(term=term), encoding="utf-8")
                receipt = {"lean_sha256": digest(module), "report_sha256": digest(report), "bindings": {identifier: {}}}
                manifest.write_text(json.dumps(receipt), encoding="utf-8")

            publish("True.intro")
            self.assertEqual(replay(manifest, report, module, "Case"), 1)
            publish("importedFact")
            with self.assertRaisesRegex(ValueError, "Lean replay failed"):
                replay(manifest, report, module, "Case")
            report.write_text("{ }", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "case report has changed"):
                replay(manifest, report, module, "Case")

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires pinned historical XML")
    def test_parallel_source_projection_preserves_real_revision_order_and_hash_checks(self):
        receipt = Path("evidence/history-source-fourth-priority-batch.json")
        acquired = sorted(manifest_checksums([receipt]).items())[:8]
        expected = dict(reversed(acquired))
        root = Path("data")
        serial = list(iter_source_witnesses(root, expected, None, None, 1))
        self.assertEqual([(revision, checksum) for revision, checksum, _, _ in serial], acquired)
        self.assertEqual(list(iter_source_witnesses(root, expected, None, None, 2)), serial)
        revision, _ = acquired[0]
        expected[revision] = "0" * 64
        with self.assertRaisesRegex(ValueError, "Acquisition hash mismatch"):
            list(iter_source_witnesses(root, expected, None, None, 2))

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires pinned historical XML")
    def test_target_receipt_requires_current_source_bytes_and_address_set(self):
        study = json.loads(Path("evidence/history-source-context-audit.json").read_bytes())
        source = study["changed_references"][0]["reference"]
        revision, checksum = source["revision"], source["source_sha256"]
        _, raw = read_history_body(Path("data"), revision)
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive = root / "api/historical-text" / f"{revision}.xml"
            archive.parent.mkdir(parents=True)
            archive.write_bytes(raw)
            addresses = {("1", "", ""), ("2", "", "")}
            cache = root / "target-cache"
            clean, _, _ = target_observations(None, root, {}, revision, addresses, None, None)
            self.assertEqual(target_observations(None, root, {}, revision, addresses, cache, "projection"), (clean, checksum, False))
            self.assertEqual(target_observations(None, root, {}, revision, addresses, cache, "projection"), (clean, checksum, True))
            receipt = cache / f"{revision}.json"
            bad = json.loads(receipt.read_bytes())
            bad["observations"][0]["status"] = "forged-status"
            receipt.write_text(json.dumps(bad), encoding="utf-8")
            self.assertEqual(target_observations(None, root, {}, revision, addresses, cache, "projection"), (clean, checksum, False))
            reduced = {("1", "", "")}
            self.assertFalse(target_observations(None, root, {}, revision, reduced, cache, "projection")[2])
            archive.unlink()
            missing, unavailable, hit = target_observations(None, root, {}, revision, reduced, cache, "projection")
            self.assertEqual([item["status"] for item in missing.values()], ["body-unavailable"])
            self.assertIsNone(unavailable)
            self.assertFalse(hit)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires pinned historical XML")
    def test_resume_checks_bytes_and_restores_a_damaged_receipt(self):
        report = json.loads(Path("evidence/history-source-context-audit.json").read_bytes())
        source = report["changed_references"][0]["reference"]
        revision, checksum = source["revision"], source["source_sha256"]
        _, raw = read_history_body(Path("data"), revision)
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            cache = root / "cache"
            body = root / "api/historical-text" / f"{revision}.xml"
            body.parent.mkdir(parents=True)
            body.write_bytes(raw)
            first, resumed = source_witnesses(root, revision, checksum, cache, "extractor")
            self.assertFalse(resumed)
            self.assertTrue(first)
            self.assertEqual(source_witnesses(root, revision, checksum, cache, "extractor"), (first, True))
            receipt = cache / f"{revision}.json"
            bad = json.loads(receipt.read_bytes())
            bad["witnesses"][0][1] += "（置換）"
            receipt.write_text(json.dumps(bad), encoding="utf-8")
            self.assertEqual(source_witnesses(root, revision, checksum, cache, "extractor"), (first, False))
            self.assertEqual(source_witnesses(root, revision, checksum, cache, "new extractor"), (first, False))
            body.write_bytes(raw + b" ")
            with self.assertRaisesRegex(ValueError, "Acquisition hash mismatch"):
                source_witnesses(root, revision, checksum, cache, "new extractor")
