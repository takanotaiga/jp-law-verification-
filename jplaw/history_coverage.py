"""Reconcile historical revision inventories against indexed and archived bodies."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import NamedTemporaryFile

from .history_text import archived_revision_ids
from .source import LAW_ID, REVISION, json_bytes, write_atomic


def coverage(root, database, missing_rows=None):
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        laws = {law for (law,) in db.execute("SELECT law FROM inventory")}
        indexed = {revision for (revision,) in db.execute("SELECT id FROM revision")}
    cache = root / "api/historical-text"
    archive = archived_revision_ids(cache)
    ledger_path = cache / "batch-failures.json"
    failures = json.loads(ledger_path.read_bytes()) if ledger_path.is_file() else {}
    histories = root / "api/history"
    digest = sha256()
    missing_digest = sha256()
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
        catalog_checksum = sha256(raw)
        digest.update(catalog_checksum.digest())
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
            if missing_rows is not None and state in {"acquisition-failed", "not-acquired"}:
                row = {"revision": revision, "law": law, "state": state,
                       "history_sha256": catalog_checksum.hexdigest(),
                       "revision_status": entry.get("current_revision_status"),
                       "enforcement_date_label": entry.get("amendment_enforcement_date")}
                if state == "acquisition-failed":
                    row["last_error"] = failures[revision]["error"]
                line = (json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
                missing_rows.write(line)
                missing_digest.update(line)
    result = {"law_count": len(laws), "missing_catalogs": absent_catalogs,
            "history_catalog_sha256": digest.hexdigest(), "historical_revision_count": len(expected),
            "counts": dict(totals), "by_law_type": dict(by_type), "by_revision_status": dict(by_status),
            "indexed_outside_catalog": sorted(indexed - expected),
            "archived_outside_catalog": sorted(archive - expected),
            "definition": "Indexed/archived describe local presence; acquisition-failed is a recorded "
                          "batch failure without a local copy. Integrity verification is separate."}
    if missing_rows is not None:
        result["missing_body_ledger"] = {"records": totals["acquisition-failed"] + totals["not-acquired"],
                                         "sha256": missing_digest.hexdigest()}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--missing-revisions", type=Path, help="Write the missing-revision JSONL ledger")
    args = parser.parse_args()
    if args.missing_revisions:
        paths = {path.resolve() for path in (args.output, args.missing_revisions, args.db)}
        if len(paths) != 3:
            parser.error("Supply distinct paths for the database, summary and revision ledger")
        args.missing_revisions.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=args.missing_revisions.parent, delete=False) as handle:
            temporary = Path(handle.name)
        try:
            with temporary.open("wb") as rows:
                result = coverage(args.data, args.db, rows)
            temporary.replace(args.missing_revisions)
        finally:
            temporary.unlink(missing_ok=True)
    else:
        result = coverage(args.data, args.db)
    write_atomic(args.output, json_bytes(result))
    print(result["historical_revision_count"], result["counts"])


if __name__ == "__main__":
    main()
