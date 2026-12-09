"""Reconcile publication reviews with the complete supplementary-reference receipt."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from .counted_supplement import STATUS
from .source import json_bytes, write_atomic


REFERENCE_FIELDS = ("revision", "path", "span", "quote", "owner", "target_scope", "source_sha256", "status")


def citation_key(row):
    return row["revision"], row["path"], tuple(row["span"])


def census_rows(receipt, census):
    fingerprint, rows = sha256(), {}
    for line in receipt:
        fingerprint.update(line)
        row = json.loads(line)
        key = citation_key(row)
        if key in rows or row["status"] != STATUS or row["legal_applicability"] != "unverified":
            raise ValueError(f"Invalid or duplicate supplementary citation: {key}")
        rows[key] = row
    if fingerprint.hexdigest() != census["output_receipt_sha256"] or len(rows) != census["references"]:
        raise ValueError("The full supplementary-reference receipt differs from the pinned audit")
    return rows


def evaluate(census_bytes, receipt, publications, projection_receipts=(), *, context_reviews=()):
    census = json.loads(census_bytes)
    census_hash = sha256(census_bytes).hexdigest()
    rows = census_rows(receipt, census)
    reviewed, summaries = {}, []
    contextual, context_summaries = {}, []
    attachments = {sha256(raw).hexdigest(): (path, raw) for path, raw in projection_receipts}
    used_attachments = set()
    sources = [(artifact, raw, reviewed, summaries) for artifact, raw in publications]
    sources.extend((artifact, raw, contextual, context_summaries) for artifact, raw in context_reviews)
    for artifact, raw, selected, selected_summaries in sources:
        report = json.loads(raw)
        if (report["supplement_report_sha256"] != census_hash
                or report["supplement_receipt_sha256"] != census["output_receipt_sha256"]):
            raise ValueError(f"The publication review belongs to a different supplementary audit: {artifact}")
        receipt_hash = report.get("publication_receipt_sha256")
        binding = {}
        if receipt_hash is not None:
            if receipt_hash not in attachments:
                raise ValueError(f"The publication projection receipt could not be verified: {artifact}")
            path, data = attachments[receipt_hash]
            used_attachments.add(receipt_hash)
            observations = (json.loads(line) for line in data.splitlines())
            binding = {"publication_receipt": path, "publication_receipt_sha256": receipt_hash}
        else:
            observations = report["projections"]
        counts = Counter()
        for observation in observations:
            reference = observation["reference"]
            key = citation_key(reference)
            matched = rows.get(key)
            if (key in reviewed or key in contextual or matched is None
                    or observation["legal_applicability"] != "unverified"
                    or any(matched[field] != reference.get(field) for field in REFERENCE_FIELDS)):
                raise ValueError(f"An original source observation does not bind one supplementary receipt row: {key}")
            disposition = observation.get("status") or observation.get("comparison") or observation.get("classification")
            observed = matched["xml_observation"]["status"]
            if not disposition or not isinstance(disposition, str):
                raise ValueError(f"Missing publication disposition: {key}")
            counts[observed, disposition] += 1
            selected[key] = disposition
        label = "publication" if selected is reviewed else "context"
        selected_summaries.append({"artifact": artifact, "sha256": sha256(raw).hexdigest(), **binding,
                                   "reviewed_references": sum(counts.values()),
                                   "outcomes": [{"visible_xml": context, label: outcome, "count": count}
                                                for (context, outcome), count in sorted(counts.items())]})
    if used_attachments != attachments.keys():
        raise ValueError("A publication projection receipt lacks a matching source report")
    remainder = Counter()
    by_amendment = defaultdict(Counter)
    for key, row in rows.items():
        if key in reviewed:
            continue
        status = row["xml_observation"]["status"]
        amendment = row["source_hint"]["law_number_key"] or "unnumbered"
        remainder[status] += 1
        by_amendment[amendment][status] += 1
    result = {"asof": census["asof"], "supplement_report_sha256": census_hash,
            "supplement_receipt_sha256": census["output_receipt_sha256"], "references": len(rows),
            "publication_compared": len(reviewed), "publication_pending": len(rows) - len(reviewed),
            "publication_statuses": dict(Counter(reviewed.values())),
            "pending_by_visible_xml_status": dict(remainder), "pending_by_amendment_number": dict(by_amendment),
            "review_artifacts": summaries, "legal_applicability": "unverified"}
    if context_reviews:
        unreviewed = Counter(row["xml_observation"]["status"] for key, row in rows.items()
                             if key not in reviewed and key not in contextual)
        result.update({"context_reviewed": len(contextual), "context_statuses": dict(Counter(contextual.values())),
                       "context_review_artifacts": context_summaries,
                       "without_publication_or_context_review": sum(unreviewed.values()),
                       "without_publication_or_context_review_by_visible_xml_status": dict(unreviewed)})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supplement-report", type=Path, default=Path("evidence/counted-supplement.json"))
    parser.add_argument("--supplement-rows", type=Path, default=Path("data/counted-supplement.jsonl"))
    parser.add_argument("--publication", type=Path, action="append", required=True)
    parser.add_argument("--context-review", type=Path, action="append", default=[],
                        help="Include a separate source-context review without counting it as publication coverage")
    parser.add_argument("--publication-rows", type=Path, action="append", default=[])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.output.resolve() in {item.resolve() for item in (
            args.supplement_report, args.supplement_rows, *args.publication, *args.context_review,
            *args.publication_rows)}:
        parser.error("the result requires its own output path")
    with args.supplement_rows.open("rb") as receipt:
        report = evaluate(args.supplement_report.read_bytes(), receipt,
                          [(path.as_posix(), path.read_bytes()) for path in args.publication],
                          [(path.as_posix(), path.read_bytes()) for path in args.publication_rows],
                          context_reviews=[(path.as_posix(), path.read_bytes()) for path in args.context_review])
    encoded = json_bytes(report)
    if args.verify:
        if args.output.read_bytes() != encoded:
            raise ValueError("The reconciled publication coverage differs from retained evidence")
    else:
        write_atomic(args.output, encoded)
    print(report["publication_compared"], "published-source comparisons;",
          report["publication_pending"], "pending publication comparison", flush=True)
    if args.context_review:
        print(report["context_reviewed"], "separate context reviews;",
              report["without_publication_or_context_review"], "without either review", flush=True)


if __name__ == "__main__":
    main()
