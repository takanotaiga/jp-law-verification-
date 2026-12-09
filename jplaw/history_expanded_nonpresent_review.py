"""Join the expanded scan's main-provision observations to their exact case reviews."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from .history_nonpresent_coverage import locator
from .history_supplement_alternatives import MAIN_STATUSES
from .source import json_bytes, write_atomic


def citation_location(citation):
    source = citation["source"]
    span = citation.get("span")
    if span is None:
        sentence, quote = citation["source_text"], citation["quote"]
        if sentence.count(quote) != 1:
            raise ValueError("The reviewed quotation does not have a unique location")
        first = sentence.index(quote)
        span = [first, first + len(quote)]
    return source["revision"], citation["path"], tuple(span)


def evaluate(scan, evidence, *, address_reviews=()):
    observed = {}
    for source in scan["references"]:
        for target in source["targets"]:
            if target["status"] in MAIN_STATUSES:
                key = locator(source), target["revision"]
                if key in observed:
                    raise ValueError(f"A nonpresent target is repeated in the scan: {key}")
                observed[key] = source, target

    reviews, receipts = {}, {}

    def load(filename):
        raw = (evidence / filename).read_bytes()
        receipts[filename] = sha256(raw).hexdigest()
        return json.loads(raw)

    def bind(citation, candidate, status, disposition, filename):
        key = citation_location(citation), candidate["revision"]
        if key not in observed or key in reviews:
            raise ValueError(f"Unsupported or duplicate case review: {key}")
        source, target = observed[key]
        if (source["source_sha256"] != citation["source"]["sha256"] or source["quote"] != citation["quote"]
                or target["source_sha256"] != candidate["sha256"] or target["status"] != status):
            raise ValueError(f"The review does not match the exact citation and candidate observation: {key}")
        reviews[key] = {"source": source, "target": target, "disposition": disposition, "evidence": filename}

    filename = "history-source-new-address-adjudication.json"
    for row in load(filename)["pairs"]:
        citation = {**row, "path": row["source_path"]}
        missing = [candidate for candidate in row["candidate_revisions"] if candidate["status"] == "address-absent"]
        if len(missing) != row["absent_candidate_pairs"]:
            raise ValueError("The dated-address review does not match its reported absence count")
        for candidate in missing:
            bind(citation, candidate, "address-absent", row["status"], filename)

    filename = "history-source-empty-main-audit.json"
    report = load(filename)
    precise = {row["revision"]: row for row in report["exact_xmls"]}
    for row in report["references"]:
        for revision in row["empty_exact_revisions"]:
            bind(row["citation"], precise[revision], "main-provision-unavailable", row["disposition"], filename)

    filename = "history-source-priority-exceptions.json"
    farm = load(filename)["farm"]
    for row in farm["observations"]:
        bind(row["source"], farm["empty_exact_revision"], "main-provision-unavailable", row["status"], filename)

    filename = "lottery-finance-supplement-reference.json"
    report = load(filename)
    pair = report["reviewed_pair"]
    bind(pair["citation"], pair["target_from_scan"], "address-absent", report["disposition"], filename)

    for review in address_reviews:
        raw = review.read_bytes()
        if review.name in receipts:
            raise ValueError(f"A review receipt name is repeated: {review.name}")
        receipts[review.name] = sha256(raw).hexdigest()
        for observation in json.loads(raw)["observations"]:
            source = observation["source_reference"]
            citation = {**source, "source": {"revision": source["revision"], "sha256": source["source_sha256"]}}
            bind(citation, observation["exact_target"], "address-absent", observation["disposition"], review.name)

    pending = sorted(observed.keys() - reviews.keys())
    return {"scope": sorted(MAIN_STATUSES), "pair_count": len(observed), "reviewed_pairs": len(reviews),
            "unreviewed_pairs": len(pending), "observed_states": dict(Counter(t["status"] for _, t in observed.values())),
            "dispositions": dict(Counter(row["disposition"] for row in reviews.values())),
            "source_evidence_sha256": receipts, "reviews": [reviews[key] for key in sorted(reviews)],
            "unreviewed": [{"source": observed[key][0], "target": observed[key][1]} for key in pending],
            "legal_applicability": "unverified"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scan", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, default=Path("evidence"))
    parser.add_argument("--address-review", "--temporal-review", type=Path, action="append", default=[])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    raw = args.scan.read_bytes()
    result = evaluate(json.loads(raw), args.evidence, address_reviews=args.address_review)
    contents = json_bytes({"scan_sha256": sha256(raw).hexdigest(), **result})
    if args.verify:
        if args.output.read_bytes() != contents:
            raise ValueError("The retained review index differs from the case evidence")
    else:
        write_atomic(args.output, contents)
    print(result["pair_count"], result["reviewed_pairs"], result["unreviewed_pairs"], result["dispositions"])


if __name__ == "__main__":
    main()
