import copy
import json
import os
from pathlib import Path
import unittest

from jplaw.copyright_broadcast_area_renumbering import NEW, OLD, check_amendments, run, text_of
from jplaw.source import json_bytes


REPORT = Path("evidence/copyright-broadcast-area-renumbering.json")
SCAN = Path("data/history-source-new-revisions-final-priority-review/nonpresent.json")


class BroadcastAreaRenumberingTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(REPORT.read_bytes())

    def test_before_and_after_use_same_area_field_only_at_different_addresses(self):
        prior, after, next_day = self.report["dated_source_target_lineage"]
        self.assertEqual(prior["radio_area"]["address"], ["14", "3", "2"])
        self.assertEqual(after["radio_area"]["address"], ["14", "2", "2"])
        self.assertEqual(after["radio_area"], next_day["radio_area"])
        self.assertEqual(text_of(prior["radio_area"]), text_of(after["radio_area"]))
        self.assertIn("氏名又は名称及び住所", text_of(prior["pre_recast_other_field_at_new_address"]))

    def test_temporal_citation_and_broadcasting_fallback_mutations_rejected(self):
        old, after, _ = self.report["dated_source_target_lineage"]
        historic, current = (text_of(s["source_paragraph"]) for s in (old, after))
        authority = self.report["publications"]
        check_amendments(authority, historic, current)
        with self.assertRaisesRegex(ValueError, "exactly the published citation substitution"):
            check_amendments(authority, historic, current.replace(NEW, OLD))
        with self.assertRaisesRegex(ValueError, "school-education scope and fallback"):
            check_amendments(authority, historic, current.replace("これが定められていない", "これが定められている"))
        altered = copy.deepcopy(authority)
        a = altered["2025-act-27"]["passages"]
        a["DA00329"] = a["DA00329"].replace(NEW, "第十四条第二項第三号")
        with self.assertRaisesRegex(ValueError, "paired citation amendment"):
            check_amendments(altered, historic, current)

    @unittest.skipUnless(os.environ.get("JPLAW_INTEGRATION") == "1", "requires original e-Gov bodies and Diet publications")
    def test_replay_original_materials(self):
        self.assertEqual(REPORT.read_bytes(), json_bytes(run(Path("data"), SCAN.read_bytes(), offline=True)))
