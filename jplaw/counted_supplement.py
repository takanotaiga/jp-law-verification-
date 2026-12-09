"""Audit the provenance and visible sibling groups of withheld supplement references."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from tempfile import NamedTemporaryFile
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from .analyze import OWNER_PROSE, json_text
from .audit import independent
from .cite import COUNTED_RELATIVE, Edition, number
from .counted_reference_index import source_bytes
from .index import visible
from .ndl_history import law_number_key
from .source import api_law, digest, json_bytes, write_atomic


STATUS = "counted-relative-supplement-context"
SCOPE = re.compile(r"/Law\[1\]/LawBody\[1\]/SupplProvision\[([1-9]\d*)\]")
EVIDENCE = "visible-xml-siblings-only"


def input_references(receipt, baseline):
    fingerprint = sha256()
    keys = set()
    revisions = defaultdict(list)
    for line in receipt:
        fingerprint.update(line)
        row = json.loads(line)
        if row["status"] != STATUS:
            continue
        key = (row["revision"], row["path"], tuple(row["span"]))
        if key in keys:
            raise ValueError(f"Duplicate supplement reference: {key}")
        keys.add(key)
        revisions[row["revision"]].append(row)
    if fingerprint.hexdigest() != baseline["receipt_sha256"] or len(keys) != baseline["status_counts"].get(STATUS, 0):
        raise ValueError("The input receipt does not match the counted-reference index report")
    return revisions


def law_number_index(db, asof):
    index = defaultdict(set)
    indexed = set()
    for law, printed in db.execute("SELECT DISTINCT law,number FROM revision"):
        indexed.add(law)
        if printed:
            index[law_number_key(printed)].add(law)
    for law, printed in db.execute(
        "SELECT law,json_extract(metadata,'$.law_info.law_num') FROM inventory WHERE asof=?", (asof,)
    ):
        if printed:
            index[law_number_key(printed)].add(law)
    return index, indexed


def supplement_attributes(raw, revision):
    document = ET.fromstring(raw)
    law = document if document.tag == "Law" else api_law(raw, revision)
    supplements = {}
    for index, element in enumerate(law.findall("LawBody/SupplProvision"), 1):
        scope = f"/Law[1]/LawBody[1]/SupplProvision[{index}]"
        label = element.find("SupplProvisionLabel")
        supplements[scope] = {"amend_law_num": element.get("AmendLawNum"),
                              "extract": element.get("Extract"),
                              "label": visible(label) if label is not None else ""}
    return supplements


def publisher_hint(metadata, host, index, indexed):
    printed = metadata["amend_law_num"]
    if printed is None:
        return {"status": "unnumbered-supplement", "host_law": host, "law_number_key": None, "candidates": []}
    key = law_number_key(printed)
    candidates = sorted(index.get(key, ()))
    if len(candidates) == 1:
        status = "unique-number-in-index" if candidates[0] in indexed else "unique-number-in-inventory-only"
    elif candidates:
        status = "ambiguous-printed-amendment-number"
    else:
        status = "amendment-number-unmatched"
    return {"status": status, "host_law": host, "law_number_key": key, "candidates": candidates}


def observation(references, raw, checksum, host, number_index, indexed):
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    supplements = supplement_attributes(raw, references[0]["revision"])
    edition_rows = []
    scopes = {ref["target_scope"] for ref in references}
    for path, (tag, numeral, deleted, hidden, quoted) in nodes.items():
        match = SCOPE.match(path)
        if match is not None and match[0] in scopes:
            edition_rows.append((path, "", match[0], tag, numeral, "", deleted, hidden, quoted, "", ""))
    edition = Edition(edition_rows)
    for ref in references:
        path, owner, scope = ref["path"], ref["owner"], ref["target_scope"]
        text = sentences.get(path, "")
        start, stop = ref["span"]
        source = nodes.get(path)
        if (checksum != ref["source_sha256"] or ref["target_revision"] != ref["revision"] or ref["target_paths"]
                or scope not in supplements or not owner.startswith(scope + "/") or not path.startswith(owner + "/")
                or source is None or source[0] != "Sentence" or any(source[2:]) or not 0 <= start < stop <= len(text)
                or ref["quote"] != ref["relative"] or text[start:stop] != ref["quote"]):
            raise ValueError(f"Supplement evidence disagrees with raw XML: {ref['revision']} {path}")
        phrase = COUNTED_RELATIVE.fullmatch(ref["relative"])
        if not phrase:
            raise ValueError(f"Not a single counted relative reference: {ref['relative']}")
        direction, quantity, unit = phrase.groups()
        if OWNER_PROSE.fullmatch(path[len(owner):]):
            status, targets = edition.counted_relative(owner, scope, direction, unit, int(number(quantity)))
        else:
            status, targets = "counted-relative-source-unresolved", []
        metadata = supplements[scope]
        yield {**ref, "source_sentence": text, "supplement": metadata, "source_hint": publisher_hint(
            metadata, host, number_index, indexed),
            "xml_observation": {"status": status, "paths": targets, "evidence_class": EVIDENCE},
            "legal_applicability": "unverified"}


def evaluate(root, db, baseline, incoming, outgoing):
    metadata = dict(db.execute("SELECT key,value FROM run_metadata"))
    if (metadata.get("index_ready") != "1" or metadata.get("asof") != baseline["asof"]
            or metadata.get("bulk_sha256") != baseline["index_bulk_sha256"]
            or digest(root / "bulk.zip") != baseline["index_bulk_sha256"]):
        raise ValueError("The counted-reference report requires the same complete pinned index and archive")
    groups = input_references(incoming, baseline)
    index, indexed = law_number_index(db, metadata["asof"])
    origins, extracts, sibling_counts = Counter(), Counter(), Counter()
    levels, combinations, examples = Counter(), defaultdict(Counter), defaultdict(list)
    scopes, hosts, amendments = set(), set(), set()
    fingerprint = sha256()
    with ZipFile(root / "bulk.zip") as archive:
        for revision, references in sorted(groups.items()):
            raw, checksum = source_bytes(root, archive, db, revision)
            host, = db.execute("SELECT law FROM revision WHERE id=?", (revision,)).fetchone()
            hosts.add(host)
            for row in observation(references, raw, checksum, host, index, indexed):
                scopes.add((revision, row["target_scope"]))
                origin, sibling = row["source_hint"]["status"], row["xml_observation"]["status"]
                printed = row["source_hint"]["law_number_key"]
                if printed:
                    amendments.add(printed)
                origins[origin] += 1
                extract = row["supplement"]["extract"]
                extracts["unmarked" if extract is None else extract] += 1
                sibling_counts[sibling] += 1
                combinations[origin][sibling] += 1
                levels[row["relative"][-1]] += 1
                if len(examples[sibling]) < 2:
                    examples[sibling].append(row)
                line = (json_text(row) + "\n").encode()
                outgoing.write(line)
                fingerprint.update(line)
    return {"asof": baseline["asof"], "bulk_sha256": baseline["index_bulk_sha256"],
            "input_receipt_sha256": baseline["receipt_sha256"], "output_receipt_sha256": fingerprint.hexdigest(),
            "references": sum(origins.values()), "revisions": len(groups), "host_laws": len(hosts),
            "supplement_blocks": len(scopes), "printed_amendment_number_keys": len(amendments),
            "source_hint_counts": dict(origins), "extract_attribute_counts": dict(extracts),
            "level_counts": dict(levels), "xml_observation_counts": dict(sibling_counts),
            "xml_observations_by_source_hint": dict(combinations), "examples": dict(examples),
            "legal_applicability": "unverified",
            "limitations": [
                "A matching amendment law number identifies a publication candidate, not the correct edition.",
                "Absent Extract does not establish completeness of the original supplementary provisions.",
                "The visible sibling groups omit intervening text absent from the XML and do not resolve historical applicability.",
                "Insufficient visible siblings are review candidates and do not establish defective legal text.",
            ]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--index-report", type=Path, default=Path("evidence/counted-reference-index.json"))
    parser.add_argument("--index-rows", type=Path, default=Path("data/counted-reference-index.jsonl"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rows", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if len({path.resolve() for path in (args.db, args.index_report, args.index_rows, args.output, args.rows)}) != 5:
        parser.error("The index, input files and output files require distinct paths")
    report = args.index_report.read_bytes()
    args.rows.parent.mkdir(parents=True, exist_ok=True)
    with (args.index_rows.open("rb") as incoming,
          sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db,
          NamedTemporaryFile(dir=args.rows.parent, delete=False) as outgoing):
        temporary = Path(outgoing.name)
        try:
            result = evaluate(args.data, db, json.loads(report), incoming, outgoing)
            result["index_report_sha256"] = sha256(report).hexdigest()
            output = json_bytes(result)
            if args.verify and args.output.read_bytes() != output:
                raise ValueError("The supplement audit does not match retained evidence")
            if not args.verify:
                write_atomic(args.output, output)
            outgoing.flush()
            temporary.replace(args.rows)
        finally:
            temporary.unlink(missing_ok=True)
    print(result["references"], "withheld supplement references", result["source_hint_counts"],
          result["xml_observation_counts"], flush=True)


if __name__ == "__main__":
    main()
