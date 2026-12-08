"""Compare history-derived editions with the official as-of endpoint."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from random import Random
import xml.etree.ElementTree as ET

from .asof_probe import probe
from .source import LAW_ID, json_bytes, write_atomic

ASOF_MINIMUM = date(2017, 4, 1)


def group_references(report, edition_count):
    if edition_count not in {"single", "multiple", "any"}:
        raise ValueError(f"Unknown candidate count filter: {edition_count}")
    groups = defaultdict(list)
    unsupported_dates = 0
    for row in report["references"]:
        size = len(row["targets"])
        eligible_count = ((size == 1 and edition_count == "single")
                          or (size > 1 and edition_count == "multiple")
                          or (size > 0 and edition_count == "any"))
        if len(row["law_candidates"]) != 1 or not eligible_count:
            continue
        day = date.fromisoformat(row["asof"])
        if day < ASOF_MINIMUM:
            unsupported_dates += 1
            continue
        law = row["law_candidates"][0]
        if not LAW_ID.fullmatch(law):
            raise ValueError(f"Invalid target law ID: {law}")
        groups[law, day].append(row)
    return groups, unsupported_dates


def evaluate(root, report, sample_size, seed, edition_count="multiple", *, offline=False):
    groups, unsupported_dates = group_references(report, edition_count)
    selected = sorted(groups)
    if sample_size is not None:
        selected = sorted(Random(seed).sample(selected, min(sample_size, len(selected))))

    def check(group):
        law, day = group
        refs = groups[group]
        addresses = sorted({tuple(row["address"]) for row in refs})
        group_details = {"law": law, "date": day.isoformat(), "citations": len(refs)}
        try:
            remote, = probe(root, law, [day], addresses, offline=offline)
        except (OSError, ValueError, ET.ParseError) as exc:
            return {**group_details, "error": str(exc)}
        hits = {(row["article"], row["paragraph"], row.get("item", "")): row["paths"]
                for row in remote["addresses"]}
        main_available = remote.get("main_available", bool(remote["main_provision"]))
        results = []
        for ref in refs:
            paths = hits[tuple(ref["address"])]
            local = next((target for target in ref["targets"]
                          if target["revision"] == remote["revision"]), None)
            results.append({"source_revision": ref["revision"], "source_sha256": ref["source_sha256"],
                            "source_path": ref["path"], "span": ref["span"], "quote": ref["quote"],
                            "address": ref["address"], "paths": paths, "catalog_match": local is not None,
                            "local_status": local["status"] if local else None,
                            "status": ("main-provision-unavailable" if not main_available
                                       else "address-present" if len(paths) == 1
                                       else "address-ambiguous" if paths else "address-not-active")})
        return {**group_details, "url": remote["url"], "edition": remote["revision"],
                "sha256": remote["sha256"], "results": results}

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(check, selected))
    checks = [row for group in results for row in group.get("results", [])]
    return {
        "sample_seed": seed if sample_size is not None else None,
        "eligible_groups": len(groups), "groups_sampled": len(selected),
        "citations_before_api_date_floor": unsupported_dates,
        "citations_checked": len(checks),
        "failed_queries": sum("error" in group for group in results),
        "edition_in_catalog": sum(row["catalog_match"] for row in checks),
        "address_statuses": dict(Counter(row["status"] for row in checks)),
        "legal_applicability": "unverified",
        "observations": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--report", type=Path, required=True)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--sample-size", type=int, default=32)
    selection.add_argument("--all-groups", action="store_true", help="Check every eligible law and date")
    parser.add_argument("--edition-count", choices=("single", "multiple", "any"), default="multiple")
    parser.add_argument("--offline", action="store_true", help="Use only previously saved API responses")
    parser.add_argument("--seed", type=int, default=424)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.sample_size < 1:
        parser.error("Sample size must be positive")
    raw = args.report.read_bytes()
    sample_size = None if args.all_groups else args.sample_size
    result = evaluate(args.data, json.loads(raw), sample_size, args.seed, args.edition_count, offline=args.offline)
    if args.edition_count != "multiple":
        result["edition_count"] = args.edition_count
    result["report_sha256"] = sha256(raw).hexdigest()
    write_atomic(args.output, json_bytes(result))
    print(result["groups_sampled"], result["citations_checked"], result["edition_in_catalog"],
          result["address_statuses"], result["failed_queries"])
    return bool(args.all_groups and result["failed_queries"])


if __name__ == "__main__":
    raise SystemExit(main())
