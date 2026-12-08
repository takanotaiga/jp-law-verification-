"""Reconcile the pinned historical citation cohort with replayed recovery evidence."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from .enactments import cohort
from .source import json_bytes, write_atomic


RECOVERIES = {
    "postal-replay": "article-slice-reconstructed-from-reviewed-enactments",
    "trust-and-corporations-replay": "article-slice-reconstructed",
    "real-property-replay": "article-slice-reconstructed",
    "civil-rehabilitation-replay": "paragraph-slice-reconstructed",
    "secured-bonds-comparison": "article-reconstructed-under-reviewed-inventory",
    "company-act-replay": "article-text-stable-under-reviewed-inventory",
    "digital-procedures-replay": "article-text-stable-under-reviewed-inventory",
    "railway-replay": "unit-reconstructed-from-reviewed-dated-amendments",
    "civil-modernization-replay": "whole-article-reconstructed-from-reviewed-replacement",
}


def citation_key(law, citation):
    return law, citation["revision"], citation["path"], tuple(citation["span"])


def reconcile(directory):
    inputs = {}

    def read(name):
        filename = f"historical-{name}.json"
        raw = (directory / filename).read_bytes()
        inputs[filename] = sha256(raw).hexdigest()
        return json.loads(raw), filename

    ndl, _ = read("ndl-index-gaps")
    references = {}
    for law, authority, citation in cohort(ndl):
        key = citation_key(law, citation)
        if key in references:
            raise ValueError(f"Duplicate historical citation cohort member: {key}")
        references[key] = {"law": law, "title": authority["title"], "citation": citation,
                           "text_status": "unverified", "legal_applicability": "unverified"}
    for name, accepted in RECOVERIES.items():
        report, filename = read(name)
        if report["legal_applicability"] != "unverified":
            raise ValueError(f"Unexpected applicability claim in {filename}")
        for body in report.get("laws", [report]):
            for result in body.get("results", [body]):
                citation = result["citation"]
                key = citation_key(body["law"], citation)
                target = references.get(key)
                if (target is None or citation != target["citation"] or result["status"] != accepted or
                        target["text_status"] != "unverified"):
                    raise ValueError(f"Unmatched, duplicated or unqualified recovery in {filename}: {key}")
                target["text_status"] = accepted
                target["evidence"] = filename
    records = [references[key] for key in sorted(references)]
    pending = [row for row in records if row["text_status"] == "unverified"]
    return {"inputs": inputs, "cohort_count": len(records), "reconstructed": len(records) - len(pending),
            "unverified": len(pending), "unverified_by_law": dict(Counter(row["law"] for row in pending)),
            "records": records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path, default=Path("evidence"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    status = reconcile(args.evidence_dir)
    raw = json_bytes(status)
    if args.verify:
        if args.output.read_bytes() != raw:
            raise ValueError("Historical recovery status differs")
    else:
        write_atomic(args.output, raw)
    print(f"{status['reconstructed']} recovered / {status['cohort_count']}; {status['unverified']} unverified")


if __name__ == "__main__":
    main()
