"""Independently reconcile archived historical XML against the production parser."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import zlib

from .audit import independent
from .history_text import manifest_checksums, read_history_body
from .index import parse
from .source import json_bytes, write_atomic


def audit(root, manifests):
    expected = manifest_checksums(manifests)
    if not expected:
        raise ValueError("At least one successful revision is required")
    counts, mismatches = Counter(), {}
    for revision, digest in sorted(expected.items()):
        try:
            body = read_history_body(root, revision)
            if body is None:
                mismatches[revision] = ["archived body missing"]
                continue
            path, raw = body
            if sha256(raw).hexdigest() != digest:
                mismatches[revision] = ["raw SHA-256 differs from acquisition manifest"]
                continue
            header, nodes, sentences = parse(raw, revision, "api", str(path), {})
            other_tags, other_nodes, other_sentences = independent(raw)
        except (ValueError, OSError, EOFError, ET.ParseError, zlib.error) as exc:
            mismatches[revision] = [str(exc)]
            continue
        projected_nodes = {path: (kind, number, deleted, hidden, quoted)
                           for _, path, _, _, kind, number, _, deleted, hidden, quoted, _, _ in nodes}
        projected_sentences = {row[1]: row[-1] for row in sentences}
        problems = []
        if other_tags != json.loads(header[-2]) or sum(other_tags.values()) != header[-1]:
            problems.append("element counts")
        if other_nodes != projected_nodes:
            problems.append("provision addresses, numbers or flags")
        if other_sentences != projected_sentences:
            problems.append("sentence paths or text")
        if problems:
            mismatches[revision] = problems
        counts.update({"parsed_revisions": 1, "elements": sum(other_tags.values()),
                       "nodes": len(other_nodes), "sentences": len(other_sentences)})
    return {"expected_revisions": len(expected), "counts": dict(counts), "mismatches": mismatches,
            "manifests": {str(path): sha256(path.read_bytes()).hexdigest() for path in manifests}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--manifest", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true", help="Require the archived audit result to match")
    args = parser.parse_args()
    result = audit(args.data, args.manifest)
    raw = json_bytes(result)
    if args.verify:
        if args.output.read_bytes() != raw:
            raise ValueError("Historical structure audit differs from replay")
    else:
        write_atomic(args.output, raw)
    print(f"Compared {result['expected_revisions']} archived revisions, "
          f"{len(result['mismatches'])} mismatches")
    return bool(result["mismatches"])


if __name__ == "__main__":
    raise SystemExit(main())
