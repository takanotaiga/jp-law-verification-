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


def evaluate(root, report, sample_size, seed, edition_count="multiple"):
    groups = defaultdict(list)
    unsupported_dates = 0
    for row in report["references"]:
        size = len(row["targets"])
        eligible_count = size == 1 if edition_count == "single" else size > 1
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
    sampled = sorted(Random(seed).sample(sorted(groups), min(sample_size, len(groups))))

    def check(group):
        law, day = group
        refs = groups[group]
        addresses = sorted({tuple(row["address"]) for row in refs})
        group_details = {"law": law, "date": day.isoformat(), "citations": len(refs)}
        try:
            remote, = probe(root, law, [day], addresses)
        except (OSError, ValueError, ET.ParseError) as exc:
            return {**group_details, "error": str(exc)}
        hits = {(row["article"], row["paragraph"], row.get("item", "")): row["paths"]
                for row in remote["addresses"]}
        results = []
        for ref in refs:
            paths = hits[tuple(ref["address"])]
            local = next((target for target in ref["targets"]
                          if target["revision"] == remote["revision"]), None)
            results.append({"source_revision": ref["revision"], "source_sha256": ref["source_sha256"],
                            "source_path": ref["path"], "span": ref["span"], "quote": ref["quote"],
                            "address": ref["address"], "paths": paths, "catalog_match": local is not None,
                            "local_status": local["status"] if local else None,
                            "status": ("main-provision-unavailable" if not remote["main_provision"]
                                       else "address-present" if len(paths) == 1
                                       else "address-ambiguous" if paths else "address-not-active")})
        return {**group_details, "url": remote["url"], "edition": remote["revision"],
                "sha256": remote["sha256"], "results": results}

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(check, sampled))
    checks = [row for group in results for row in group.get("results", [])]
    return {
        "sample_seed": seed, "eligible_groups": len(groups), "groups_sampled": len(sampled),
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
    parser.add_argument("--sample-size", type=int, default=32)
    parser.add_argument("--edition-count", choices=("single", "multiple"), default="multiple")
    parser.add_argument("--seed", type=int, default=424)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.sample_size < 1:
        parser.error("Sample size must be positive")
    raw = args.report.read_bytes()
    result = evaluate(args.data, json.loads(raw), args.sample_size, args.seed,
                      args.edition_count)
    if args.edition_count == "single":
        result["edition_count"] = "single"
    result["report_sha256"] = sha256(raw).hexdigest()
    write_atomic(args.output, json_bytes(result))
    print(result["groups_sampled"], result["citations_checked"], result["edition_in_catalog"],
          result["address_statuses"], result["failed_queries"])


if __name__ == "__main__":
    main()
