"""Bind explicit 別表一の項 citations to rows of an unnumbered main appendix."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from xml.etree import ElementTree
from zipfile import ZipFile

from .audit import independent
from .cite import NUM, normalized_law_number, number, quoted_before
from .counted_reference_index import source_bytes
from .index import visible
from .numbered_appendix import LAW_NUMBER_SUFFIX, MAIN, source_projection
from .source import digest, json_bytes, write_atomic


ROWS = Path("data/numbered-appendix-references.jsonl")
APPENDIX_REPORT = Path("evidence/numbered-appendix-references.json")
EVIDENCE = Path("evidence/appendix-row-references.json")
ROW_WORDING = re.compile(rf"別表(?P<number>{NUM})(?:の項|ノ項)")
UNNUMBERED = re.compile(rf"別表(?:（第{NUM}条(?:第{NUM}項)?(?:関係)?）)?")
GROUP_LABEL = re.compile(r"(?P<number>[〇零一二三四五六七八九十百千万]+)[ \t　]+\S.*")
ROW_SUFFIXES = ("の項", "ノ項")
TABLE_KINDS = {"TableStruct", "Table", "TableRow", "TableColumn", "Sentence"}


def unnumbered_labels(labels):
    return [path for path, (tag, _, title, *flags) in labels.items()
            if tag == "AppdxTable" and not any(flags) and UNNUMBERED.fullmatch(title.strip())]


def table_rows(law, labels, nodes, sentences):
    paths = unnumbered_labels(labels)
    if len(paths) != 1:
        return {"status": "unnumbered-main-table-unverified", "appendix_paths": paths}
    appendix_path, = paths
    appendix = law.find("." + appendix_path.removeprefix("/Law[1]"))
    if appendix is None:
        raise ValueError("The two XML traversals disagree on the appendix path")
    title, = appendix.findall("AppdxTableTitle")
    parsed_title = visible(title)
    if labels[appendix_path][2] != parsed_title:
        raise ValueError("Independent appendix title differs from XML label")
    context = {"appendix_path": appendix_path, "title": parsed_title}
    structures = appendix.findall("TableStruct")
    if len(structures) != 1 or len(structures[0].findall("Table")) != 1:
        return {**context, "status": "unnumbered-table-shape-unverified"}
    table = structures[0].find("Table")
    if any(row.tag != "TableRow" for row in table):
        return {**context, "status": "unnumbered-table-row-layout-unverified"}
    table_path = appendix_path + "/TableStruct[1]/Table[1]"
    if (nodes[table_path][0] != "Table" or any(nodes[table_path][2:]) or not len(table)):
        return {**context, "status": "unnumbered-table-row-layout-unverified"}

    physical, simple, grouped = [], [], []
    for i, row in enumerate(table, 1):
        row_path = f"{table_path}/TableRow[{i}]"
        if nodes[row_path][0] != "TableRow" or any(nodes[row_path][2:]) or not len(row):
            return {**context, "status": "unnumbered-table-row-layout-unverified"}
        cell_path = row_path + "/TableColumn[1]"
        first = row[0]
        if (first.tag != "TableColumn" or nodes[cell_path][0] != "TableColumn"
                or any(nodes[cell_path][2:]) or len(first) != 1 or first[0].tag != "Sentence"):
            return {**context, "status": "unnumbered-table-label-layout-unverified"}
        label_path = cell_path + "/Sentence[1]"
        text = visible(first[0]).strip()
        if sentences[label_path].strip() != text or any(nodes[label_path][2:]):
            raise ValueError("Independent raw row label differs from XML sentence")
        attrs = {key.lower(): value for key, value in first.attrib.items()}
        spanning = any(key.lower() in {"colspan", "rowspan"} for cell in row for key in cell.attrib)
        physical.append({"row_path": row_path, "width": len(row), "spanning": spanning})
        if re.fullmatch(NUM, text):
            simple.append({"number": number(text), "printed_number": text,
                           "path": row_path, "label_path": label_path, "physical_row": i})
        elif (prefix := GROUP_LABEL.fullmatch(text)):
            numeral = prefix["number"]
            # Group paths are recorded as heading cells. Descendant physical rows and fee columns require separate analysis.
            grouped.append({"number": number(numeral), "printed_number": numeral,
                            "path": row_path, "label_path": label_path, "physical_row": i,
                            "label_cell_rowspan": attrs.get("rowspan", "1")})

    projected = {**context, "table_path": table_path, "physical_rows": len(physical)}
    if not grouped and simple and not any(row["spanning"] for row in physical):
        first = simple[0]["physical_row"]
        if (first in {1, 2} and [r["physical_row"] for r in simple] == list(range(first, len(physical) + 1))
                and [r["number"] for r in simple] == [str(i) for i in range(1, len(simple) + 1)]
                and len({r["width"] for r in physical}) == 1
                and (first == 1 or not sentences[table_path + "/TableRow[1]/TableColumn[1]/Sentence[1]"].strip())):
            return {**projected, "status": "dense-printed-row-numbers", "rows": simple,
                    "leading_header_rows": first - 1}
    if grouped and any(row["spanning"] for row in physical):
        # The current known grouped layout uses vertical 漢数字 headings and Arabic nested test rows.
        if [r["number"] for r in grouped] == [str(i) for i in range(1, len(grouped) + 1)]:
            return {**projected, "status": "merged-layout-printed-numbered-groups", "rows": grouped}
    return {**projected, "status": "unnumbered-table-row-labels-unverified"}


def project_xml(raw, *, include_table):
    if b"<!DOCTYPE" in raw.upper():
        raise ValueError("DTD in appendix row XML")
    root = ElementTree.fromstring(raw)
    law = root if root.tag == "Law" else root.find("law_full_text/Law")
    if law is None:
        raise ValueError("Missing Law element")
    _, nodes, sentences = independent(raw, extra_kinds=TABLE_KINDS)
    if include_table:
        labels, _, _ = source_projection(raw)
        table = table_rows(law, labels, nodes, sentences)
    else:
        table = None
    return law.findtext("LawNum"), nodes, sentences, table


def row_reference(ref, text, source_nodes, target_number, table):
    start, end = ref["span"]
    stop = end + 2
    if (not 0 <= start < end < stop <= len(text) or text[start:end] != ref["quote"]
            or text[end:stop] not in ROW_SUFFIXES):
        raise ValueError("The original XML no longer contains the pinned candidate span")
    phrase = text[start:stop]
    context = {"row_quote": phrase, "row_span": [start, stop], "following_characters": text[stop:stop + 14],
               "scope": "table-row-only", "legal_applicability": "unverified"}
    match = ROW_WORDING.fullmatch(phrase)
    if (not match or quoted_before(text, start) or not ref["path"].startswith(MAIN + "/")
            or source_nodes[ref["path"]][0] != "Sentence" or any(source_nodes[ref["path"]][2:])):
        return {**context, "status": "row-reference-context-unverified", "target_paths": []}
    ordinal = number(match["number"])
    if ref["number"] != [ordinal]:
        raise ValueError("Source row label differs from the pinned candidate")
    local = ref["basis"] == "sentence-start-local-assumption" and start == 0 and ref["target_revision"] == ref["revision"]
    numbered_law = LAW_NUMBER_SUFFIX.search(text[:start]) if ref["basis"] == "named-law-as-of-inventory" else None
    named = numbered_law and normalized_law_number(numbered_law["number"]) == normalized_law_number(target_number)
    if not local and not named:
        return {**context, "status": "row-appendix-owner-unverified", "target_paths": []}
    matched = [row for row in table.get("rows", []) if row["number"] == ordinal]
    if len(matched) != 1:
        status = "row-number-match-unverified" if "rows" in table else table["status"]
        return {**context, "status": status, "target_paths": []}
    row, = matched
    if table["status"] == "merged-layout-printed-numbered-groups":
        return {**context, "status": "row-group-label-present-cell-reference-unverified",
                "group": row, "target_paths": []}
    status = "printed-row-match" if local else "printed-row-match-cited-column-unverified"
    return {**context, "status": status, "row": row, "target_paths": [row["path"]]}


def review(root, db, receipt_path, appendix_report):
    baseline = json.loads(appendix_report)
    metadata = dict(db.execute("SELECT key,value FROM run_metadata"))
    if (metadata.get("index_ready") != "1" or metadata["asof"] != baseline["asof"]
            or metadata["bulk_sha256"] != baseline["bulk_sha256"] or digest(root / "bulk.zip") != baseline["bulk_sha256"]):
        raise ValueError("Expected the same pinned index and official archive as the appendix report")
    checksum = sha256()
    refs = []
    count = 0
    with receipt_path.open("rb") as stream:
        for line in stream:
            count += 1
            checksum.update(line)
            ref = json.loads(line)
            if ref["kind"] != "table" or ref["status"] != "unparsed-target-labels" or len(ref["number"]) != 1:
                continue
            text, = db.execute("SELECT text FROM sentence WHERE revision=? AND path=?",
                               (ref["revision"], ref["path"])).fetchone()
            if text[ref["span"][1]:].startswith(ROW_SUFFIXES):
                refs.append((ref, text))
    if (checksum.hexdigest() != baseline["receipt_sha256"] or count != baseline["reference_count"]
            or len(refs) != 69):
        raise ValueError("The pinned appendix receipt or row-reference cohort differs")
    revisions = {row["revision"] for row, _ in refs}
    targets = {row["target_revision"] for row, _ in refs}
    projections, checksums = {}, {}
    with ZipFile(root / "bulk.zip") as archive:
        for revision in sorted(revisions | targets):
            raw, checksums[revision] = source_bytes(root, archive, db, revision)
            projections[revision] = project_xml(raw, include_table=revision in targets)
    results = []
    for row, text in refs:
        source, target = row["revision"], row["target_revision"]
        _, nodes, texts, _ = projections[source]
        law_number, _, _, table = projections[target]
        if (texts[row["path"]] != text or checksums[source] != row["source_sha256"]
                or checksums[target] != row["target_sha256"]):
            raise ValueError("The current original XML does not bind the selected row reference")
        results.append({**row, "baseline_status": row["status"],
                        **row_reference(row, text, nodes, law_number, table)})
    groups = {revision: {"sha256": checksums[revision], **projections[revision][3]} for revision in sorted(targets)}
    return {"appendix_report_sha256": sha256(appendix_report).hexdigest(), "receipt_sha256": checksum.hexdigest(),
            "bulk_sha256": baseline["bulk_sha256"], "source_revisions": len(revisions), "target_revisions": len(targets),
            "status_counts": dict(Counter(row["status"] for row in results)), "target_tables": groups,
            "references": results, "positive_legal_defects": 0, "legal_applicability": "unverified"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--rows", type=Path, default=ROWS)
    parser.add_argument("--appendix-report", type=Path, default=APPENDIX_REPORT)
    parser.add_argument("--output", type=Path, default=EVIDENCE)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        result = review(args.data, db, args.rows, args.appendix_report.read_bytes())
    raw = json_bytes(result)
    if args.verify:
        if args.output.read_bytes() != raw:
            raise ValueError("Stored row reference analysis differs from raw-XML replay")
    else:
        write_atomic(args.output, raw)
    print(result["status_counts"])


if __name__ == "__main__":
    main()
