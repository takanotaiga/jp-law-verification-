"""Audit exact historical bodies still missing and check date-selected alternatives."""

import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
from pathlib import Path

from .asof_probe import archive_asof, asof_urls, has_asof_archive, inspect_response
from .crossref_asof import evaluate as compare_date_selected
from .crossref_asof_audit import audit, audit_census
from .history_text import read_history_body
from .source import LAW_ID, REVISION, json_bytes, write_atomic


def latest_failures(manifests):
    failures = {}
    for path, raw in manifests.items():
        for row in json.loads(raw):
            revision = row["revision"]
            if not REVISION.fullmatch(revision):
                raise ValueError(f"Invalid acquisition receipt revision: {revision}")
            if "error" in row:
                failures[revision] = {"receipt": str(path), "observation": row}
            else:
                failures.pop(revision, None)
    return failures


def evaluate(root, source, manifests, *, offline=False):
    scan = json.loads(source)
    selected = [row for row in scan["references"] if any(target["status"] == "body-unavailable" for target in row["targets"])]
    failures = latest_failures(manifests)
    counts = Counter(target["revision"] for row in selected for target in row["targets"]
                     if target["status"] == "body-unavailable")
    missing = [{"revision": revision, "citation_pairs": total, "last_failure": failures.get(revision)}
               for revision, total in sorted(counts.items())]
    subset = {"references": selected}
    edition_count = "any" if any(len(row["targets"]) == 1 for row in selected) else "multiple"
    alternatives = compare_date_selected(root, subset, None, 0, edition_count=edition_count, offline=offline)
    if edition_count == "any":
        alternatives["edition_count"] = edition_count
    coverage = audit_census(alternatives, subset)
    checked = audit(root, alternatives)
    if checked["mismatches"]:
        raise ValueError(f"Official date-selected XML differs from the report: {checked['mismatches']}")
    return {"baseline_sha256": sha256(source).hexdigest(),
            "failure_manifest_sha256": {str(path): sha256(raw).hexdigest() for path, raw in manifests.items()},
            "remaining_unavailable_pairs": sum(counts.values()), "remaining_unavailable_editions": len(counts),
            "distinct_references_with_missing_bodies": len(selected), "exact_bodies": missing,
            "date_selected": alternatives, "date_query_coverage": coverage, "independent_comparison": checked["counts"],
            "legal_applicability": "unverified"}


def restore_date_responses(root, observations):
    for group in observations:
        if "error" in group:
            continue
        law, day, revision = group["law"], group["date"], group["edition"]
        identity = REVISION.fullmatch(revision)
        urls = asof_urls(law, day)
        if (not LAW_ID.fullmatch(law) or date.fromisoformat(day).isoformat() != day or identity is None or identity[1] != law
                or group["url"] not in urls):
            raise ValueError("The retained date-response identity is invalid")
        path = root / "api/asof-text" / law / f"{day}.xml"
        if has_asof_archive(path):
            continue
        archive = read_history_body(root, revision)
        if archive and sha256(archive[1]).hexdigest() == group["sha256"] and inspect_response(archive[1], law) == revision:
            archive_asof(path, archive[1], group["url"], urls[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--failure-manifest", type=Path, action="append", required=True,
                        help="Acquisition receipts in order from oldest to newest")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--restore-asof", action="store_true",
                        help="Restore missing retained date-response bytes from exact archives with identical hashes")
    args = parser.parse_args()
    retained = args.output.read_bytes() if args.verify else None
    if args.restore_asof:
        if retained is None:
            parser.error("--restore-asof requires a retained report and --verify")
        restore_date_responses(args.data, json.loads(retained)["date_selected"]["observations"])
    report = evaluate(args.data, args.report.read_bytes(), {p: p.read_bytes() for p in args.failure_manifest},
                      offline=args.offline)
    encoded = json_bytes(report)
    if args.verify:
        if retained != encoded:
            raise ValueError("Missing historical candidate evidence differs from replay")
    else:
        write_atomic(args.output, encoded)
    alternatives = report["date_selected"]
    print(report["remaining_unavailable_editions"], "exact bodies;", report["remaining_unavailable_pairs"],
          "candidate pairs; date-selected", alternatives["address_statuses"])


if __name__ == "__main__":
    main()
