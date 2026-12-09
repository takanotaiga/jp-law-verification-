"""Rebind repeated pre-repeal citation wording to reviewed source sentences."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from .audit import independent
from .history_text import read_history_body
from .source import api_law, json_bytes, write_atomic


def citation_address(row):
    return tuple(row["law_candidates"]), tuple(row["address"])


def evaluate(root, report, cases):
    by_revision = defaultdict(list)
    for row in report["references"]:
        if row["status"] == "pre-cessation-context-unresolved":
            by_revision[row["revision"]].append(row)
    groups, records = defaultdict(Counter), []
    for revision, rows in sorted(by_revision.items()):
        body = read_history_body(root, revision)
        if body is None:
            raise ValueError(f"Missing archived source body: {revision}")
        _, raw = body
        checksum = sha256(raw).hexdigest()
        api_law(raw, revision)
        _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
        for row in rows:
            path = row["path"]
            text = sentences[path]
            qualifier = row["temporal_qualifier"]
            start, end = row["span"]
            qualifier_start, qualifier_end = qualifier["span"]
            if (checksum != row["source_sha256"] or nodes[path][0] != "Sentence" or any(nodes[path][2:])
                    or not 0 <= qualifier_start < qualifier_end == start < end <= len(text)
                    or text[start:end] != row["quote"] or text[qualifier_start:qualifier_end] != qualifier["quote"]):
                raise ValueError(f"Pre-repeal source witness differs from archived XML: {revision} {path}")
            address = citation_address(row)
            reviewed = cases.get(address)
            scope = ("no-reviewed-address" if reviewed is None else
                     "exact-source-sentence" if text == reviewed else "wording-differs-from-reviewed-sentence")
            groups[address][scope] += 1
            records.append({**{key: row[key] for key in ("revision", "source_sha256", "path", "quote", "span", "asof",
                                                         "law_candidates", "address", "temporal_qualifier")},
                            "source_sentence_sha256": sha256(text.encode()).hexdigest(), "scope": scope})
    return {"source_revisions": len(by_revision), "rechecked_references": len(records),
            "groups": [{"laws": list(laws), "address": list(address), "counts": dict(counts)}
                       for (laws, address), counts in sorted(groups.items())],
            "legal_applicability": "unverified", "references": records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--crossrefs", type=Path, default=Path("data/history-backlog-source-frozen.json"))
    parser.add_argument("--agricultural", type=Path, default=Path("evidence/agricultural-mechanization-repeal.json"))
    parser.add_argument("--postal", type=Path, default=Path("evidence/postal-life-insurance-repeal.json"))
    parser.add_argument("--output", type=Path, default=Path("evidence/history-pre-repeal-coverage.json"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    paths = {"crossrefs": args.crossrefs, "agricultural": args.agricultural, "postal": args.postal}
    if len({path.resolve() for path in (*paths.values(), args.output)}) != 4:
        parser.error("Use distinct paths for the source scan, case audits and result")
    sources = {role: path.read_bytes() for role, path in paths.items()}
    scan, agricultural, postal = (json.loads(raw) for raw in sources.values())
    cases = {citation_address(agricultural["source_reference"]): agricultural["current_tax_item"]["text"],
             citation_address(postal["citation"]["reference"]): postal["citation"]["source_sentence"]}
    if len(cases) != 2:
        raise ValueError("The reviewed former citations must identify two distinct addresses")
    report = evaluate(args.data, scan, cases)
    report["inputs_sha256"] = {role: sha256(raw).hexdigest() for role, raw in sources.items()}
    content = json_bytes(report)
    if args.verify:
        if args.output.read_bytes() != content:
            raise ValueError("Repeated citation evidence differs from replay")
    else:
        write_atomic(args.output, content)
    print(f"{report['rechecked_references']} original source sentences across {report['source_revisions']} revisions")
    print(report["groups"])


if __name__ == "__main__":
    main()
