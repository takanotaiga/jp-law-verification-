from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.prove import check
from jplaw.same_article_opposition import NAMESPACE, generate, run, validate_witness
from jplaw.source import json_bytes


REPORT = Path("evidence/same-article-opposition.json")
CERTIFICATES = Path("evidence/cases/SameArticleOppositionCertificates.lean")
MANIFEST = Path("evidence/same-article-opposition-certificates.json")


class SameArticleOppositionTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_all_screen_candidates_have_both_modes_and_traceable_source(self):
        rows = self.report["candidates"]
        self.assertEqual(self.report["screen_counts"]["sentences"], 2_184_745)
        self.assertEqual(self.report["candidate_count"], len(rows))
        self.assertEqual(self.report["status_counts"]["unreviewed"], len(rows) - 2)
        for row in rows:
            self.assertIn(row["revision"], self.report["source_revisions"])
            self.assertEqual({w["mode"] for w in row["witnesses"]}, {"obligation", "prohibition"})
            for witness in row["witnesses"]:
                start, end = witness["span"]
                self.assertEqual(witness["text"][start:end], witness["quote"])
                self.assertTrue(witness["path"].startswith(row["article_path"] + "/"))

    def test_actual_scopes_and_counterfactuals_replay_and_fail_if_scope_removed(self):
        code, bindings = generate(self.report)
        manifest = json.loads(MANIFEST.read_bytes())
        self.assertEqual(CERTIFICATES.read_bytes(), code)
        self.assertEqual(manifest["bindings"], bindings)
        self.assertEqual(manifest["report_sha256"], sha256(REPORT.read_bytes()).hexdigest())
        result, output = check(CERTIFICATES, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(result, output)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "Mutated.lean"
            self.assertIn(b'["duty"]', code)
            path.write_bytes(code.replace(b'["duty"]', b'[]'))
            valid, output = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
            self.assertFalse(valid)
            self.assertIn("rfl", output)

    def test_source_projection_rejects_quote_and_inoperative_mutations(self):
        witness = self.report["candidates"][0]["witnesses"][0]
        path = witness["path"]
        text = {path: witness["text"]}
        validate_witness(({path: ("Sentence", "1", 0, 0, 0)}, text), witness)
        for label, projection, finding in (
            ("source hidden", ({path: ("Sentence", "1", 0, 1, 0)}, text), witness),
            ("quote moved", ({path: ("Sentence", "1", 0, 0, 0)}, text), {**witness, "quote": "他の行為"}),
        ):
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, "source differs"):
                validate_witness(projection, finding)

    @unittest.skipUnless(os.environ.get("JPLAW_CORPUS_INTEGRATION") == "1", "requires the pinned corpus")
    def test_full_screen_replay(self):
        report = run(Path("data"), Path("data/law.db"), offline=True)
        self.assertEqual(REPORT.read_bytes(), json_bytes(report))
