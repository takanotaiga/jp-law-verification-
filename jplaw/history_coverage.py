"""Reconcile historical revision inventories against indexed and archived bodies."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from .history_text import archived_revision_ids
from .source import LAW_ID, REVISION, json_bytes, write_atomic


def coverage(root, database):
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        laws = {law for (law,) in db.execute("SELECT law FROM inventory")}
        indexed = {revision for (revision,) in db.execute("SELECT id FROM revision")}
    cache = root / "api/historical-text"
    archive = archived_revision_ids(cache)
    ledger_path = cache / "batch-failures.json"
    failures = json.loads(ledger_path.read_bytes()) if ledger_path.is_file() else {}
    histories = root / "api/history"
    digest = sha256()
    expected = set()
    absent_catalogs = []
    totals = Counter()
    by_type, by_status = defaultdict(Counter), defaultdict(Counter)
    for law in sorted(laws):
        if not LAW_ID.fullmatch(law):
            raise ValueError(f"Invalid law ID in inventory: {law}")
        path = histories / f"{law}.json"
        if not path.is_file():
            absent_catalogs.append(law)
            continue
        raw = path.read_bytes()
        catalog = json.loads(raw)
        info = catalog["law_info"]
        if info["law_id"] != law:
            raise ValueError(f"History identity mismatch: {law}")
        digest.update(law.encode("ascii"))
        digest.update(sha256(raw).digest())
        for entry in catalog["revisions"]:
            revision = entry["law_revision_id"]
            parts = REVISION.fullmatch(revision)
            if not parts or parts[1] != law or revision in expected:
                raise ValueError(f"Invalid or duplicate revision: {revision}")
            expected.add(revision)
            state = ("indexed" if revision in indexed else
                     "archived" if revision in archive else
                     "acquisition-failed" if revision in failures else "not-acquired")
            totals[state] += 1
            by_type[entry.get("law_type") or info.get("law_type") or "unknown"][state] += 1
            by_status[entry.get("current_revision_status") or "unknown"][state] += 1
    return {"law_count": len(laws), "missing_catalogs": absent_catalogs,
            "history_catalog_sha256": digest.hexdigest(), "historical_revision_count": len(expected),
            "counts": dict(totals), "by_law_type": dict(by_type), "by_revision_status": dict(by_status),
            "indexed_outside_catalog": sorted(indexed - expected),
            "archived_outside_catalog": sorted(archive - expected),
            "definition": "Indexed/archived describe local presence; acquisition-failed is a recorded "
                          "batch failure without a local copy. Integrity verification is separate."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = coverage(args.data, args.db)
    write_atomic(args.output, json_bytes(result))
    print(result["historical_revision_count"], result["counts"])


if __name__ == "__main__":
    main()
