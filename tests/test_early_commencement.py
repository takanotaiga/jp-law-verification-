from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.early_commencement import NAMESPACE, evaluate, generate, inline_rule, selector_membership
from jplaw.prove import check
from jplaw.source import json_bytes


HISTORY = Path("evidence/local-government-history.json")
EARLIER = Path("evidence/local-government-preinaugural.json")
REVIEW = Path("research/local-government-early-commencement.json")
REPORT = Path("evidence/local-government-early-commencement.json")
CERTIFICATES = Path("evidence/cases/EarlyCommencementCertificates.lean")
MANIFEST = Path("evidence/local-government-early-commencement-certificates.json")
TAX, HEALTH, EDUCATION = "0000085401", "0000084666", "0000048851"


def read(path):
    return json.loads(path.read_bytes())


class EarlyCommencementTests(unittest.TestCase):
    def test_no_inference_from_mixed_namespaces_or_partial_selection(self):
        target = ("supplement", "条", 16)
        self.assertTrue(selector_membership("附則第九条、第十六条及び第十八条の規定", target))
        self.assertTrue(selector_membership("附則第十四条から第十七条までの規定", target))
        self.assertFalse(selector_membership("第十六条の規定", target))
        self.assertIsNone(selector_membership("第十六条の規定", target, continuing_numbers=True))
        self.assertIsNone(selector_membership("附則第十六条（第一項を除く。）の規定", target))
        self.assertIsNone(selector_membership("第五条並びに附則第十六条の規定", target))

    def test_proviso_uses_only_outer_delimiters(self):
        text = "第一条（「は公布の日から、」の部分を除く。）は平成十二年一月一日から、附則第二条は公布の日から施行する。"
        rules = inline_rule(text, {"anchor": "DA00001"}, "1999-04-01")
        self.assertEqual([(item["number"], item["window"]["latest"]) for item in rules],
                         [(1, "2000-01-01"), (2, "1999-04-01")])
        self.assertIn("附則第二条", rules[1]["selector"])
        with self.assertRaisesRegex(ValueError, "Unbalanced"):
            inline_rule("第一条（「公布の日）は公布の日から施行する。", {}, "1999-04-01")

    def test_manifest_sources_and_kernel_mutations(self):
        report = read(REPORT)
        source, bindings = generate(report)
        manifest = read(MANIFEST)
        self.assertEqual(source, CERTIFICATES.read_bytes())
        self.assertEqual(bindings, manifest["bindings"])
        for name, expected in manifest["kernel_inputs"].items():
            self.assertEqual(sha256(Path(name).read_bytes()).hexdigest(), expected)
        checked, output = check(CERTIFICATES, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(checked, output)
        for mode in ("overlap", "unresolved-selector", "window-exceeds-threshold"):
            changed = deepcopy(report)
            if mode == "window-exceeds-threshold":
                specimen = next(item for item in changed["records"] if item["all_own_scheduled_windows_end_before_definition"])
                specimen["schedule"]["general"]["latest"] = "2000-04-01"
            else:
                specimen = next(item for item in changed["records"] if item["id"] == TAX)
                specimen["target_openings"][0]["rules"][1]["applies"] = True if mode == "overlap" else None
            lean, names = generate(changed)
            with self.subTest(mode=mode), TemporaryDirectory() as directory:
                path = Path(directory) / "Mutation.lean"
                path.write_bytes(lean)
                accepted, output = check(path, names, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(accepted, output)
                self.assertIn("error:", output)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires official archived enactments")
class OfficialEarlyCommencementTests(unittest.TestCase):
    def test_replay_numbered_target_dates_and_interlaw_witness(self):
        report = read(REPORT)
        computed = evaluate(Path("data"), read(HISTORY), read(EARLIER), read(REVIEW), offline=True)
        self.assertEqual(json_bytes(computed), json_bytes({k: v for k, v in report.items() if k != "inputs"}))
        self.assertEqual(len(computed["records"]), 196)
        rows = {row["id"]: row for row in computed["records"]}
        self.assertEqual(rows[TAX]["target_openings"][0]["window"]["latest"], "2000-01-01")
        self.assertTrue(rows[HEALTH]["target_footprint"]["reaches_article_2"])
        self.assertEqual(rows[HEALTH]["target_openings"][0]["window"]["latest"], "1999-04-01")
        self.assertEqual(rows[EDUCATION]["schedule"]["exceptions"][0]["window"]["latest"], "1956-06-30")
        self.assertIsNone(rows[EDUCATION]["target_openings"][0]["window"])
