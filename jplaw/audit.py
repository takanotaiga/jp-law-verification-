"""Independent Expat streaming audit of source hashes, paths, counts, and text."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from time import monotonic
from xml.parsers import expat
import argparse
import json
import sqlite3
import zipfile

from .source import json_bytes, write_atomic

KINDS = {"MainProvision", "SupplProvision", "Preamble", "Part", "Chapter", "Section",
         "Subsection", "Division", "Article", "Paragraph", "Item"}
SUBLEVELS = {f"Subitem{level}" for level in range(1, 11)}


def independent(raw, *, extra_kinds=(), collect_sentences=True):
    parser = expat.ParserCreate()
    def reject_dtd(*_):
        raise ValueError("DTD")

    parser.StartDoctypeDeclHandler = reject_dtd
    stack, tags, sentences, nodes, collectors = [], Counter(), {}, {}, []
    discovered = False

    def start(name, attr):
        nonlocal discovered
        if not stack and (name != "Law" or discovered):
            return
        if not stack:
            discovered = True
            path = "/Law[1]"
        else:
            parent = stack[-1]
            parent[2][name] += 1
            path = f"{parent[1]}/{name}[{parent[2][name]}]"
        tags[name] += 1
        deleted = attr.get("Delete") in ("1", "true")
        hidden = attr.get("Hide") in ("1", "true")
        quoted = name in {"AmendProvision", "NewProvision"}
        if stack:
            deleted |= stack[-1][3]
            hidden |= stack[-1][4]
            quoted |= stack[-1][5]
        stack.append((name, path, Counter(), deleted, hidden, quoted))
        if collect_sentences and name == "Sentence":
            collectors.append((len(stack), path, []))
        if name in KINDS or name in extra_kinds or name in SUBLEVELS or name.startswith(("Appdx", "SupplProvisionAppdx")):
            nodes[path] = (name, attr.get("Num", ""), int(deleted), int(hidden), int(quoted))

    def chars(data):
        if collectors and not any(name == "Rt" for name, *_ in stack):
            for _, _, parts in collectors:
                parts.append(data)

    def end(name):
        if not stack:
            return
        if collectors and collectors[-1][0] == len(stack):
            _, path, parts = collectors.pop()
            sentences[path] = "".join(parts)
        stack.pop()

    parser.StartElementHandler, parser.EndElementHandler = start, end
    if collect_sentences:
        parser.CharacterDataHandler = chars
    parser.Parse(raw, True)
    if not discovered:
        raise ValueError("No Law element")
    return tags, nodes, sentences


def audit(root, db_path, output):
    timer = monotonic()
    db = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True)
    meta = dict(db.execute("SELECT key,value FROM run_metadata"))
    if meta.get("index_ready") != "1":
        raise ValueError("Index is incomplete")
    rows = list(db.execute("SELECT id,source,locator,sha256,tags,elements FROM revision ORDER BY id"))
    errors, totals = {}, Counter()
    with zipfile.ZipFile(root / "bulk.zip") as archive:
        for i, (revision, source, locator, digest, tags, count) in enumerate(rows, 1):
            raw = archive.read(locator) if source == "bulk" else (root / "api/text" / f"{revision}.xml").read_bytes()
            audit_tags, audit_nodes, audit_sentences = independent(raw)
            indexed_nodes = {p: (k, n, d, h, q) for p, k, n, d, h, q in db.execute(
                "SELECT path,kind,num,deleted,hidden,quoted FROM node WHERE revision=?", (revision,))}
            indexed_sentences = dict(db.execute("SELECT path,text FROM sentence WHERE revision=?", (revision,)))
            failures = []
            if sha256(raw).hexdigest() != digest:
                failures.append("raw SHA-256")
            if audit_tags != json.loads(tags) or sum(audit_tags.values()) != count:
                failures.append("tag counts")
            if audit_nodes != indexed_nodes:
                failures.append("node addresses, number fields, or flags")
            if audit_sentences != indexed_sentences:
                failures.append("sentence paths or projected text")
            if failures:
                errors[revision] = failures
            totals.update({"revisions": 1, "elements": sum(audit_tags.values()),
                           "nodes": len(audit_nodes), "sentences": len(audit_sentences)})
            if i % 512 == 0:
                print(f"Independent audit: {i}/{len(rows)}", flush=True)
    result = {"counts": dict(totals), "mismatches": errors, "elapsed_seconds": round(monotonic()-timer, 3)}
    write_atomic(output, json_bytes(result))
    print(f"Independently audited {len(rows)} revisions, {len(errors)} mismatches", flush=True)
    return bool(errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--out", type=Path, default=Path("evidence/source-audit.json"))
    args = parser.parse_args()
    raise SystemExit(audit(args.data, args.db, args.out))


if __name__ == "__main__":
    main()
