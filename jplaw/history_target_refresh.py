"""Recheck previously unavailable citation targets against archived revision bodies."""
import argparse
from collections import Counter
from datetime import date
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

from .audit import independent
from .cite import Edition
from .crossref_asof_audit import address_paths
from .history_crossrefs import compare_reports
from .history_text import read_history_body
from .index import parse
from .source import json_bytes, write_atomic


def subset(report, before):
    references = [ref for ref in report["references"]
                  if ref["targets"] and (before is None or date.fromisoformat(ref["asof"]) < before)]
    return {"references": references,
            "edition_results": dict(Counter(t["status"] for ref in references for t in ref["targets"]))}


def refresh(root, prior):
    @lru_cache(maxsize=32)
    def load(revision):
        body = read_history_body(root, revision)
        if body is None:
            return None
        path, raw = body
        header, nodes, _ = parse(raw, revision, "api", str(path), {})
        _, audit_nodes, _ = independent(raw)
        return Edition(row[1:] for row in nodes), audit_nodes, header[10]

    def update(target, address):
        if target["status"] != "body-unavailable":
            return target
        body = load(target["revision"])
        if body is None:
            return target
        edition, audit_nodes, checksum = body
        matches = edition.targets.get((edition.main, *address), ())
        paths = sorted(path for path, deleted, hidden in matches if not deleted and not hidden)
        if paths != address_paths(audit_nodes, address):
            raise ValueError(f"Independent target reconstruction differs: {target['revision']} {address}")
        status = ("main-provision-unavailable" if not edition.main
                  else "address-ambiguous" if len(paths) > 1
                  else "address-present" if paths
                  else "address-deleted-or-hidden" if matches else "address-absent")
        return {**target, "status": status, "paths": paths, "source_sha256": checksum,
                "verification": "production and independent XML address paths agree"}

    references = [{**ref, "targets": [update(target, ref["address"]) for target in ref["targets"]]}
                  for ref in prior["references"]]
    return {"references": references,
            "edition_results": dict(Counter(t["status"] for ref in references for t in ref["targets"]))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--before", type=date.fromisoformat)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--queue-only", action="store_true",
                        help="Write the selected baseline for history_text --citation-report")
    args = parser.parse_args()
    raw = args.report.read_bytes()
    prior = subset(json.loads(raw), args.before)
    if args.queue_only:
        write_atomic(args.output, json_bytes(prior))
        return
    result = refresh(args.data, prior)
    result["comparison"] = compare_reports(prior, result)
    result["source_report_sha256"] = sha256(raw).hexdigest()
    result["date_before"] = args.before.isoformat() if args.before else None
    write_atomic(args.output, json_bytes(result))
    print(result["comparison"])


if __name__ == "__main__":
    main()
