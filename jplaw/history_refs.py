"""Measure explicit same-edition main-provision references in archived XML."""
import argparse
from collections import Counter
from pathlib import Path
import json
import re

from .cite import EDITION_CUE, Edition, Titles, citations
from .history_text import read_history_body
from .index import parse
from .source import REVISION, json_bytes, write_atomic

SELF = {"この法律", "この政令", "この省令", "この府令", "この命令", "この規則"}
CONTEXT_CUE = re.compile(r"旧(?:法|民法|特許法)|施行日前|施行の日.{0,15}前")


def check_revision(raw, revision, locator, expected_hash):
    header, nodes, sentences = parse(raw, revision, "api", locator, {})
    if header[10] != expected_hash:
        raise ValueError(f"Acquisition hash mismatch for {revision}")
    projection = Edition(node[1:] for node in nodes)
    titles = Titles(())
    rows = []
    for _, path, _, scope, _, _, _, active, quoted, text in sentences:
        if not active or quoted or not projection.main or scope != projection.main:
            continue
        for cite in citations(text, titles):
            if cite.law not in SELF or not cite.article or cite.supplement or cite.relative:
                continue
            address = [cite.article, cite.paragraph, cite.item]
            paths = []
            if cite.inherited or EDITION_CUE.search(text) or CONTEXT_CUE.search(text):
                status = "context-unresolved"
            elif cite.item and not cite.paragraph:
                status = "paragraph-context-unresolved"
            else:
                matches = projection.targets.get((projection.main, *address), ())
                paths = [p for p, deleted, hidden in matches if not deleted and not hidden]
                if len(paths) > 1:
                    status = "address-ambiguous"
                elif paths:
                    status = "address-present"
                elif matches:
                    status = "address-deleted-or-hidden"
                else:
                    status = "address-absent"
            rows.append({"revision": revision, "source_sha256": expected_hash,
                         "path": path, "quote": cite.quote, "span": [cite.start, cite.end],
                         "address": address, "target_paths": paths, "status": status,
                         "legal_applicability": "unverified"})
    return rows


def evaluate(root, manifests):
    expected = {}
    for manifest in manifests:
        for row in json.loads(manifest.read_bytes()):
            if "error" in row:
                continue
            revision = row["revision"]
            if not REVISION.fullmatch(revision) or expected.setdefault(revision, row["sha256"]) != row["sha256"]:
                raise ValueError(f"Invalid or conflicting manifest entry: {revision}")
    results = []
    for revision, digest in sorted(expected.items()):
        body = read_history_body(root, revision)
        if body is None:
            raise ValueError(f"Missing archived body: {revision}")
        path, raw = body
        results.extend(check_revision(raw, revision, str(path), digest))
    return {"revisions": len(expected), "statuses": dict(Counter(row["status"] for row in results)),
            "references": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--manifest", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = evaluate(args.data, args.manifest)
    write_atomic(args.output, json_bytes(result))
    print(result["revisions"], result["statuses"])


if __name__ == "__main__":
    main()
