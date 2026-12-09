"""Bind printed historical-reference markers to NDL identities and raw XML spans."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from .cite import LAW_ONLY, quoted_before
from .history_target_refresh import verified_source_texts
from .ndl_history import law_number_key
from .source import json_bytes, write_atomic


LEFT_MARKERS = ("廃止前の", "失効前の", "改正前の", "改正後の", "旧")
SELECTOR = re.compile(r"の規定による(?P<boundary>廃止前|失効前|改正前|改正後)の")


def reference_key(ref):
    return ref["revision"], ref["path"], *ref["span"]


def markers(text, span, title):
    """Keep only markers adjoining this reference at literal, unquoted boundaries."""
    start, stop = span
    if quoted_before(text, start):
        return []
    result = []
    if title and start > 0 and text[start - 1] in "（(":
        title_start = start - len(title) - 1
        if title_start >= 0 and text[title_start:start - 1] == title:
            for marker in LEFT_MARKERS:
                marker_start = title_start - len(marker)
                if (marker_start >= 0 and text[marker_start:title_start] == marker
                        and not (marker == "旧" and text[max(0, marker_start - 1):marker_start] == "新")):
                    result.append({"role": "edition-qualifier", "marker": marker,
                                   "span": [marker_start, title_start], "title_span": [title_start, start - 1]})
                    break
    if match := SELECTOR.match(text, stop):
        result.append({"role": "boundary-selector", "marker": match["boundary"],
                       "span": list(match.span())})
    return result


def catalogue_rows(catalogue, originals):
    linked = {}
    for entry in catalogue["entries"]:
        matches = {record["ndl_id"]: record for record in entry.get("matches", [])}
        for row in entry["references"]:
            source = row["source"]
            if source["status"] != "law-unavailable":
                continue
            key = reference_key(source)
            number = LAW_ONLY.match(source["quote"])
            if (key in linked or originals.get(key) != source or number is None
                    or entry["law_number"] != law_number_key(number[0])):
                raise ValueError(f"NDL citation does not match the frozen source: {key}")
            record = None
            if row["status"] == "linked-catalog-record":
                identifier, = row["ndl_candidates"]
                record = matches[identifier]
            linked[key] = entry["law_number"], row["status"], record
    if linked.keys() != originals.keys():
        raise ValueError("NDL coverage differs from the frozen missing-law cohort")
    return linked


def evaluate(root, baseline_raw, catalogue_raw):
    baseline = json.loads(baseline_raw)
    catalogue = json.loads(catalogue_raw)
    baseline_hash = sha256(baseline_raw).hexdigest()
    if catalogue["baseline_sha256"] != baseline_hash:
        raise ValueError("The NDL audit was produced from a different reference scan")
    selected = [ref for ref in baseline["references"] if ref["status"] == "law-unavailable"]
    originals = {reference_key(ref): ref for ref in selected}
    if len(originals) != len(selected):
        raise ValueError("The frozen scan contains duplicate source locators")
    linked = catalogue_rows(catalogue, originals)
    observations, records = {}, {}
    for ref, text in verified_source_texts(root, selected, explicit_addresses=True):
        key = reference_key(ref)
        number, identity_status, record = linked[key]
        identifier = record["ndl_id"] if record else None
        if record:
            records[identifier] = {field: record[field] for field in ("title", "effect_status", "announcement", "sources")}
        signals = markers(text, ref["span"], record["title"] if record else None)
        observations[key] = {"source": ref, "law_number": number, "identity_status": identity_status,
                             "ndl_id": identifier, "printed_markers": signals,
                             **({"original_sentence": text} if signals or record is None else {})}
    rows = list(observations.values())
    ndl_search = {field: catalogue[field] for field in ("law_numbers", "citations", "index_statuses", "failed_law_lookups")}
    return {"baseline_sha256": baseline_hash, "ndl_report_sha256": sha256(catalogue_raw).hexdigest(),
            "ndl_search": ndl_search,
            "source_audit": {"revisions": len({key[0] for key in observations}), "spans": len(observations)},
            "law_numbers": len({row["law_number"] for row in rows}),
            "identity_statuses": dict(Counter(row["identity_status"] for row in rows)),
            "marker_counts": dict(Counter(mark["role"] + ":" + mark["marker"]
                                          for row in rows for mark in row["printed_markers"])),
            "without_marker": sum(not row["printed_markers"] for row in rows),
            "catalogue_records": records, "references": rows,
            "legal_applicability": "unverified"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--ndl-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = evaluate(args.data, args.baseline.read_bytes(), args.ndl_report.read_bytes())
    encoded = json_bytes(result)
    if args.verify:
        if args.output.read_bytes() != encoded:
            raise ValueError("The retained NDL citation context differs from the raw replay")
    else:
        write_atomic(args.output, encoded)
    print(result["source_audit"], result["identity_statuses"], result["marker_counts"], result["without_marker"])


if __name__ == "__main__":
    main()
