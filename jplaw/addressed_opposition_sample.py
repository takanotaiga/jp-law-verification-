"""Freeze a disjoint source-only sample for the address-constrained model evaluation."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from .opposition_sample import candidate_key
from .source import json_bytes, write_atomic


SEED = "e6d19696f7f465eec146c490a1c40fc2c5f2f5bd"
SIZE = 12


def article_key(row):
    return row["revision"][:15], row["article_number"]


def select(screen_raw, prior_raw):
    screen, prior = json.loads(screen_raw), json.loads(prior_raw)
    checksum = sha256(screen_raw).hexdigest()
    if prior["screen_sha256"] != checksum:
        raise ValueError("The earlier evaluation and new sample must refer to the same original screen")
    candidates = screen["candidates"]
    identities = {candidate_key(row) for row in candidates}
    if len(candidates) != len(identities) or len(identities) != screen["candidate_count"]:
        raise ValueError("The sampling frame must have every unique candidate")
    excluded = {article_key(row) for row in [*prior["review"], *screen["reviewed_cases"]]}
    eligible = []
    for row in candidates:
        if article_key(row) in excluded:
            continue
        rank = sha256(json.dumps([SEED, *candidate_key(row)], ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
        eligible.append((rank, row))
    if len(eligible) < SIZE:
        raise ValueError("Too few independent candidates remain")
    cases = []
    for rank, row in sorted(eligible, key=lambda pair: pair[0])[:SIZE]:
        source = screen["source_revisions"][row["revision"]]
        cases.append({"case_id": rank, "revision": row["revision"], "article_path": row["article_path"],
                      "article_number": row["article_number"], "source_sha256": source["sha256"],
                      "source_member": source["member"],
                      "witnesses": [{key: witness[key] for key in ("mode", "path", "span")} for witness in row["witnesses"]]})
    return {"seed_commit": SEED, "sample_size": SIZE, "initial_candidates": len(candidates),
            "eligible_candidates": len(eligible), "excluded_article_count": len(excluded),
            "pinned_bulk_sha256": screen["bulk_sha256"], "asof": screen["asof"], "screen_sha256": checksum,
            "previous_review_sha256": sha256(prior_raw).hexdigest(),
            "rule": "Exclude the law ID and printed article number of every prior reviewed sample and modeled case. Rank remaining cases by SHA-256 of compact UTF-8 JSON [seed commit, revision, article XML path, action fragment]. Take the lowest 12 hashes.",
            "cases": cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screen", type=Path, default=Path("evidence/same-article-opposition.json"))
    parser.add_argument("--prior", type=Path, default=Path("evidence/opposition-probability-review.json"))
    parser.add_argument("--sample", type=Path, default=Path("evidence/addressed-opposition-sample.json"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = select(args.screen.read_bytes(), args.prior.read_bytes())
    expected = json_bytes(result)
    if args.verify:
        if args.sample.read_bytes() != expected:
            raise ValueError("The retained sample differs from the frozen selection rule")
    else:
        write_atomic(args.sample, expected)
    print(result["sample_size"], "of", result["eligible_candidates"], "disjoint candidates", flush=True)


if __name__ == "__main__":
    main()
