"""Audit a historical citation scan and retain its exact archive dependencies."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

from .history_target_refresh import verify_source_spans
from .history_text import manifest_checksums
from .source import REVISION, digest, json_bytes, write_atomic


def scan_counts(report, expected):
    rows = report["references"]
    locations, source_revisions, missing_editions = set(), set(), set()
    hashes, states, pairs = {}, Counter(), Counter()
    if report["revisions"] != len(expected):
        raise ValueError("Source revision count differs from the pinned acquisitions")
    for row in rows:
        revision = row["revision"]
        position = revision, row["path"], *row["span"]
        if position in locations or revision not in expected or expected[revision] != row["source_sha256"]:
            raise ValueError(f"Repeated or unpinned citation source: {position}")
        locations.add(position)
        source_revisions.add(revision)
        states[row["status"]] += 1
        chosen = set()
        for target in row["targets"]:
            edition, checksum, state = target["revision"], target["source_sha256"], target["status"]
            if not REVISION.fullmatch(edition) or edition in chosen:
                raise ValueError(f"Invalid or repeated target at {position}")
            chosen.add(edition)
            pairs[state] += 1
            if edition in hashes and hashes[edition] != checksum:
                raise ValueError(f"Target availability or hash changed within the report: {edition}")
            hashes[edition] = checksum
            if state == "body-unavailable":
                if checksum is not None or target["paths"]:
                    raise ValueError(f"Unavailable edition has XML evidence: {edition}")
                missing_editions.add(edition)
            elif not checksum or not re.fullmatch(r"[0-9a-f]{64}", checksum):
                raise ValueError(f"Target XML hash is missing or malformed: {edition}")
    if states != report["statuses"] or pairs != report["edition_results"]:
        raise ValueError("Recorded counts differ from the citation rows")
    return {"source_revisions": len(expected), "source_revisions_with_references": len(source_revisions),
            "references": len(rows), "reference_statuses": dict(states), "edition_statuses": dict(pairs),
            "candidate_editions": len(hashes), "missing_candidate_editions": len(missing_editions),
            "missing_candidate_laws": len({revision.split("_", 1)[0] for revision in missing_editions})}, hashes


def audit(data, database, manifests, report_path):
    source = report_path.read_bytes()
    report = json.loads(source)
    recorded = manifest_checksums(manifests)
    counts, targets = scan_counts(report, recorded)
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.execute("BEGIN")
        indexed = dict(db.execute("SELECT id, sha256 FROM revision"))
        asof, bulk_hash = [db.execute("SELECT value FROM run_metadata WHERE key=?", (field,)).fetchone()[0]
                           for field in ("asof", "bulk_sha256")]
    dependencies = []
    for revision, checksum in sorted(targets.items()):
        if revision in indexed:
            if checksum != indexed[revision]:
                raise ValueError(f"Indexed target hash differs from the recorded scan: {revision}")
        elif checksum:
            dependencies.append({"revision": revision, "sha256": checksum})
    spans = verify_source_spans(data, report["references"])
    return {"asof": asof, "bulk_sha256": bulk_hash, "report_sha256": sha256(source).hexdigest(),
            "source_manifests": {str(path): digest(path) for path in manifests},
            "target_archive_manifest_sha256": sha256(json_bytes(dependencies)).hexdigest(),
            "target_archive_dependencies": len(dependencies), "counts": counts,
            "independent_source_spans": spans, "scope": "Explicitly numbered cross-law citations in unquoted main-provision XML",
            "legal_applicability": "unverified"}, dependencies


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--target-manifest", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    paths = [args.report, args.db, args.output, args.target_manifest, *args.manifest]
    if len({path.resolve() for path in paths}) != len(paths):
        parser.error("Use distinct paths for the scan, database, manifests and audit")
    receipt, targets = audit(args.data, args.db, args.manifest, args.report)
    for path, value in ((args.output, receipt), (args.target_manifest, targets)):
        content = json_bytes(value)
        if args.verify:
            if path.read_bytes() != content:
                raise ValueError(f"Historical scan evidence differs from replay: {path}")
        else:
            write_atomic(path, content)
    print(receipt["counts"], receipt["independent_source_spans"])


if __name__ == "__main__":
    main()
