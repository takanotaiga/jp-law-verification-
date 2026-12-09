from datetime import date
import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jplaw.asof_compaction import archive_paths, scan
from jplaw.asof_probe import archive_asof, asof_urls, compressed_asof_path, read_asof_body


LAW = "129AC0000000089"
DAY = date(2018, 4, 1)
REVISION = f"{LAW}_20180401_429AC0000000044"
RAW = (f'<response><law_info><law_id>{LAW}</law_id></law_info>'
       f'<revision_info><law_revision_id>{REVISION}</law_revision_id></revision_info>'
       '<law_full_text><Law><LawBody><LawTitle>民法</LawTitle><MainProvision/></LawBody></Law></law_full_text></response>').encode()


class AsOfCompactionTests(unittest.TestCase):
    def test_compaction_preserves_the_response_and_actual_endpoint(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "api/asof-text" / LAW / f"{DAY}.xml"
            canonical, alternate = asof_urls(LAW, DAY)
            archive_asof(path, RAW, alternate, canonical)
            rejection = path.with_suffix(".pre-floor-rejection.xml")
            rejection.write_bytes(b"retained HTTP error")
            paths = archive_paths(root)
            self.assertEqual(paths, [(LAW, DAY.isoformat())])
            before = scan(root, paths, apply=False, workers=1)
            after = scan(root, paths, apply=True, workers=2)
            self.assertLess(after["stored_after_bytes"], before["stored_after_bytes"])
            self.assertEqual(after["responses"], before["responses"])
            self.assertEqual(after["responses_sha256"], before["responses_sha256"])
            self.assertFalse(path.exists())
            self.assertEqual(rejection.read_bytes(), b"retained HTTP error")
            self.assertEqual(read_asof_body(root, LAW, DAY, offline=True), (RAW, REVISION, alternate))
            replayed = scan(root, paths, apply=True, workers=1)
            self.assertEqual(replayed["stored_after_bytes"], after["stored_after_bytes"])
            self.assertEqual(replayed["responses"], after["responses"])
            with self.assertRaisesRegex(ValueError, "different date response"):
                archive_asof(path, RAW + b"\n", canonical, canonical)

    def test_interrupted_migration_retains_conflicting_plain_and_gzip_copies(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "api/asof-text" / LAW / f"{DAY}.xml"
            canonical, _ = asof_urls(LAW, DAY)
            archive_asof(path, RAW, canonical, canonical)
            compressed = compressed_asof_path(path)
            compressed.write_bytes(gzip.compress(RAW + b"\n"))
            with self.assertRaisesRegex(ValueError, "Plain and compressed date responses differ"):
                scan(root, archive_paths(root), apply=True, workers=1)
            self.assertEqual(path.read_bytes(), RAW)
            self.assertEqual(gzip.decompress(compressed.read_bytes()), RAW + b"\n")
            compressed.write_bytes(gzip.compress(RAW))
            self.assertEqual(read_asof_body(root, LAW, DAY, offline=True), (RAW, REVISION, canonical))
            self.assertEqual(scan(root, archive_paths(root), apply=True, workers=1)["count"], 1)
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
