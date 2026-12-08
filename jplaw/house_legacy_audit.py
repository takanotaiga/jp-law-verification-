"""Inventory legacy House paragraphs and Gazette witnesses for earlier amendments."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re

from .enactments import GAZETTE_SITE, HOUSE_PARAGRAPH_CLASSES, HOUSE_SITE, cohort, gazette_manifest, house_document
from .ndl_history import get_json, law_number_key, lookup
from .source import json_bytes, write_atomic


def occurrences(document, name):
    pattern = re.compile(name)
    if pattern.fullmatch(""):
        raise ValueError("A title locator must consume text")
    return [
        {"paragraph": ordinal, "anchor": anchor, "span": list(match.span()), "text": text}
        for ordinal, (anchor, text) in enumerate(document.paragraphs, 1)
        for match in pattern.finditer(text)
    ]


def house_record(root, link, name, *, offline, expected=None):
    document, source = house_document(root, link, expected=expected, offline=offline, expanded_layout=True)
    anchors = Counter(anchor for anchor, _ in document.paragraphs if anchor)
    return {**source, "legal_paragraphs": len(document.paragraphs), "anchored_paragraphs": sum(anchors.values()),
            "duplicate_anchors": sorted(anchor for anchor, n in anchors.items() if n > 1),
            "title_occurrences": occurrences(document, name) if name else []}


def expanded_inventory(root, raw, *, offline):
    original = json.loads(raw)
    selected = [(entry["law"], publication) for entry in original["entries"] for publication in entry["publications"]
                if publication["kind"] == "House-enactment-HTML" and publication["anchored_legal_paragraphs"] == 0]

    def acquire(item):
        law, old = item
        source = house_record(root, old["url"], None, expected=old["sha256"], offline=offline)
        return {"law": law, "previous_anchored_paragraphs": old["anchored_legal_paragraphs"], **source}

    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(acquire, selected))


def predecessor_inventory(root, ndl, law, before, name, *, offline):
    catalogues = [c for identifier, c, _ in cohort(ndl) if identifier == law]
    if not catalogues or any(c != catalogues[0] for c in catalogues):
        raise ValueError(f"No single catalogue record for {law}")
    catalogue = catalogues[0]
    fresh = lookup(root, law_number_key(catalogue["announcement"]), offline=offline)
    if [r for r in fresh["matches"] if r["ndl_id"] == catalogue["ndl_id"]] != [catalogue]:
        raise ValueError("Archived NDL index differs from the predecessor inventory")
    events = [event for event in catalogue["events"] if not event["promulgated"] or event["promulgated"] < before]

    def acquire(event):
        key = event["related_ndl_id"]
        if not re.fullmatch(r"\d{10}", key):
            raise ValueError(f"Invalid NDL identifier: {key}")
        urls, relation = get_json(root, "detail/relationUrl", {"lawId": key}, offline=offline)
        stubs = urls["relation_url_law_list"]
        house = [
            house_record(root, link["disp_uri"], name, offline=offline) for link in stubs
            if link["site_nm"] == HOUSE_SITE and link["disp_uri"]
        ]
        gazette = [
            gazette_manifest(root, link["disp_uri"], offline=offline) for link in stubs
            if link["site_nm"] == GAZETTE_SITE and link["disp_uri"]
        ]
        return {"event": event, "relation_source": relation, "house": house, "gazette": gazette}

    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(acquire, events))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--ndl-report", type=Path, required=True)
    parser.add_argument("--law", required=True)
    parser.add_argument("--before", type=date.fromisoformat, required=True)
    parser.add_argument("--title-pattern", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    inventory, ndl = args.inventory.read_bytes(), args.ndl_report.read_bytes()
    rechecked = expanded_inventory(args.data, inventory, offline=args.offline)
    predecessors = predecessor_inventory(args.data, json.loads(ndl), args.law, args.before.isoformat(),
                                         args.title_pattern, offline=args.offline)
    result = json_bytes({
        "inventory_sha256": sha256(inventory).hexdigest(), "ndl_report_sha256": sha256(ndl).hexdigest(),
        "layout": {"paragraph_classes": sorted(HOUSE_PARAGRAPH_CLASSES), "aligned_container": "mainlayout"},
        "rechecked": rechecked,
        "law": args.law, "before": args.before.isoformat(), "title_pattern": args.title_pattern,
        "predecessor_events": predecessors, "historical_text_and_applicability": "unverified",
    })
    if args.verify:
        if args.output.read_bytes() != result:
            raise ValueError("House legacy audit differs")
    else:
        write_atomic(args.output, result)
    print(f"{sum(r['legal_paragraphs'] > 0 for r in rechecked)}/{len(rechecked)} legacy enactments with text; "
          f"{sum(bool(r['house'] or r['gazette']) for r in predecessors)}/{len(predecessors)} "
          "predecessor events have a House or Gazette witness")


if __name__ == "__main__":
    main()
