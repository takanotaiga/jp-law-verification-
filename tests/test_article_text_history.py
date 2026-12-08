from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.article_text_history import NAMESPACE, address, audit, footprint, generate
from jplaw.prove import check
from jplaw.railway_permission_transition import NAMESPACE as TRANSITION_NAMESPACE
from jplaw.railway_permission_transition import audit as transition_audit, generate as transition_generate, worlds
from jplaw.source import json_bytes


REVIEW = Path("research/railway-history.json")
NDL = Path("evidence/historical-ndl-index-gaps.json")
REPLAY = Path("evidence/historical-railway-replay.json")
CERT = Path("evidence/cases/RailwayHistoricalCertificates.lean")
TRANSITION = Path("evidence/railway-permission-transition.json")
TRANSITION_CERT = Path("evidence/cases/RailwayPermissionTransitionCertificates.lean")


def read(path):
    return json.loads(path.read_bytes())


class ArticleTextHistoryTests(unittest.TestCase):
    def test_suffix_order_and_article_range_are_preserved(self):
        target = address("第十八条の二")
        self.assertEqual(target, (18, 2))
        self.assertEqual(target, address("第十八条ノ二"))
        nearby = {"anchor": "A1", "text": "第十八条の三第六項を削る。"}
        self.assertEqual(footprint([nearby], target, [[1, 2]])["explicit"], [(18, 3)])
        for text, error in (
            ("第十八条第一項から第十八条の三第二項までを削る。", "Unreviewed change"),
            ("第十八条の三乃至第十八条の二を削る。", "Reversed article range"),
            ("第十七条から前条までを削る。", "Unresolved relative article range"),
        ):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, error):
                footprint([{**nearby, "text": text}], target, [[1, 2]])

    def test_kernel_replays_and_rejects_wrong_text_date_or_inventory(self):
        replay = read(REPLAY)
        source, bindings = generate(replay)
        self.assertEqual(source, CERT.read_bytes())
        valid, trace = check(CERT, bindings, axiom_free=True, namespace=NAMESPACE)
        self.assertTrue(valid, trace)
        missing = deepcopy(replay)
        missing["reviews"].pop()
        moved = deepcopy(replay)
        insertion, = [r["articles"]["18_2"]["change"] for r in moved["reviews"] if r["articles"]["18_2"]["change"]]
        insertion.update(earliest="2006-10-02", latest="2006-10-02")
        bad_edit = deepcopy(replay)
        first = next(r["articles"]["3"]["change"] for r in bad_edit["reviews"] if r["articles"]["3"]["change"])
        first["edit"]["old"] = "認可"
        scoped = deepcopy(replay)
        scoped["reviews"][0]["articles"]["18_2"]["residual_scope"]["ranges"].append([[18], [18, 3]])
        for changed in (missing, moved, bad_edit, scoped):
            altered, bindings = generate(changed)
            with TemporaryDirectory() as directory:
                path = Path(directory) / "Changed.lean"
                path.write_bytes(altered)
                valid, trace = check(path, bindings, axiom_free=True, namespace=NAMESPACE)
                self.assertFalse(valid, trace)
                self.assertIn("type mismatch", trace)

    def test_pending_application_is_distinct_from_licence_holding(self):
        self.assertIn((True, False, True, False, True), worlds())
        self.assertIn((None, True, False, None, False), worlds())
        replay = read(TRANSITION)
        source, bindings = transition_generate(replay)
        self.assertEqual(source, TRANSITION_CERT.read_bytes())
        valid, trace = check(TRANSITION_CERT, bindings, axiom_free=True, namespace=TRANSITION_NAMESPACE)
        self.assertTrue(valid, trace)
        swapped = source.replace(b"evaluate boundary licence application", b"evaluate boundary application licence")
        self.assertNotEqual(swapped, source)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "Swapped.lean"
            path.write_bytes(swapped)
            valid, trace = check(path, bindings, axiom_free=True, namespace=TRANSITION_NAMESPACE)
            self.assertFalse(valid, trace)
            self.assertIn("type mismatch", trace)


@unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "Requires archived official publications")
class OfficialArticleTextHistoryTests(unittest.TestCase):
    def test_history_binds_both_editions_and_the_same_act_commencement(self):
        report = audit(Path("data"), read(REVIEW), read(NDL), offline=True)
        self.assertEqual(json_bytes(report), json_bytes({k: v for k, v in read(REPLAY).items() if k != "inputs"}))
        self.assertEqual(len(report["results"]), 3)
        self.assertEqual(len(report["reviews"]), 24)
        self.assertEqual(len(report["comparison_editions"]), 2)
        self.assertEqual(len(report["supplementary_sources"]["平成28年法律第19号"]), 1)
        self.assertIsNone(report["articles"]["18_2"]["original"])
        row, = [r for r in report["reviews"] if r["articles"]["18_2"]["change"]]
        self.assertEqual(row["timing"]["cross_law_witness"]["date"], "2006-10-01")
        attestations = row["timing"]["cross_law_witness"]["cabinet_order_attestations"]
        self.assertEqual(len(attestations), 2)
        self.assertTrue(all("平成十八年十月一日" in o["clause"] for o in attestations))

        rejected = read(REVIEW)
        amended, = [r for r in rejected["amendments"] if r["ndl_id"] == "0000105713"]
        amended["commencement"]["shared"]["start"] = "CA00003"
        with self.assertRaisesRegex(ValueError, "does not attest"):
            audit(Path("data"), rejected, read(NDL), offline=True)

    def test_permission_and_application_paragraphs_match_three_publications(self):
        report = transition_audit(Path("data"), read(REPLAY), offline=True)
        self.assertEqual(json_bytes(report), json_bytes({k: v for k, v in read(TRANSITION).items()
                                                        if k not in {"historical_sha256", "evaluation"}}))
        self.assertEqual([p["anchor"] for p in report["house"]["paragraphs"]], ["DA00106", "DA00107"])
        self.assertEqual(report["semantics"]["specific_licence_or_application_history"], "unverified")
