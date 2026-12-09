"""Audit exact temperature-column headings and integer-endpoint schedules."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import re
import sqlite3
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from .audit import independent
from .source import digest, json_bytes, write_atomic
from .sprinkler_temperature import interval


HEADINGS = ("標示温度", "標示温度の区分", "標示温度区分", "取り付ける場所の最高周囲温度", "温度",
            "温度の範囲（度）", "温度範囲（度）", "常用の温度", "設定表示温度等の範囲", "安全弁の作動温度の範囲")
CELL = re.compile(r"/TableRow\[(\d+)\]/TableColumn\[(\d+)\]/Sentence\[(\d+)\]")


def find_columns(db):
    return db.execute(f"""
        SELECT s.revision,s.path,s.text FROM sentence s
        WHERE s.active=1 AND s.quoted=0 AND s.text IN ({','.join('?' for _ in HEADINGS)})
        AND s.path GLOB '*/TableRow[[]1]/TableColumn[[]*]/Sentence[[]1]'
        ORDER BY s.revision,s.path
    """, HEADINGS)


def classify(cells, column, *, complex_layout=False):
    columns = {position for position, parts in cells[1].items() if len(parts) == 1}
    role = "first-column-temperature" if column == 1 else "other-temperature-column"
    marked_placement = [parts[0]["text"] for _, parts in sorted(cells[1].items()) if len(parts) == 1] == [
        "取り付ける場所の最高周囲温度", "標示温度"]
    if marked_placement and column == 2:
        role = "marked-temperature-output-of-installation-table"
    if role == "other-temperature-column":
        return {"status": "other-column-scope-unreviewed", "role": role}
    if (complex_layout or sorted(cells) != list(range(1, len(cells) + 1)) or len(cells) < 3
            or any(set(row) != columns or any(len(parts) != 1 for parts in row.values()) for row in cells.values())):
        return {"status": "nonrectangular-or-multiple-sentences", "role": role}
    ranges = []
    for row_number in range(2, len(cells) + 1):
        cell, = cells[row_number][column]
        try:
            bounds = interval(cell["text"])
        except ValueError:
            return {"status": "unsupported-interval-wording", "role": role, "first_unsupported_cell": cell}
        ranges.append({**cell, "bounds": bounds})
    if any(lo is not None and hi is not None and (lo > hi or lo == hi and not closed)
           for lo, hi, closed in (row["bounds"] for row in ranges)):
        return {"status": "unsupported-empty-interval", "role": role, "ranges": ranges}
    gaps, overlaps = [], []
    for left, right in zip(ranges, ranges[1:]):
        previous_lower, upper, closed = left["bounds"]
        lower, _, _ = right["bounds"]
        if upper is None or lower is None or (previous_lower is not None and previous_lower >= lower):
            return {"status": "unsupported-open-or-ordering", "role": role, "ranges": ranges}
        if upper < lower:
            gaps.append({"left": left["path"], "right": right["path"], "twice_midpoint": upper + lower,
                         "has_unassigned_integer": lower - upper > int(closed)})
        elif upper > lower or closed:
            overlaps.append({"left": left["path"], "right": right["path"], "boundary_degrees": lower})
    return {"status": "numeric-boundaries-checked", "role": role, "ranges": ranges,
            "gap_candidates": gaps, "overlap_candidates": overlaps}


def run(root, database):
    groups = defaultdict(list)
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        meta = dict(db.execute("SELECT key,value FROM run_metadata"))
        if meta["index_ready"] != "1" or digest(root / "bulk.zip") != meta["bulk_sha256"]:
            raise ValueError("The pinned bulk snapshot must be present")
        for revision, path, header in find_columns(db):
            groups[revision].append((path, header))
        source_locations = {revision: db.execute("SELECT source,locator,sha256 FROM revision WHERE id=?",
                                                 (revision,)).fetchone() for revision in groups}
        total_revisions, = db.execute("SELECT count(*) FROM revision").fetchone()
        total_sentences, = db.execute("SELECT count(*) FROM sentence").fetchone()
    results, sources = [], {}
    with ZipFile(root / "bulk.zip") as archive:
        for revision, headings in groups.items():
            source, locator, checksum = source_locations[revision]
            if source == "bulk":
                raw = archive.read(locator)
            elif source == "api":
                raw = (root / "api" / "text" / f"{revision}.xml").read_bytes()
            else:
                raise ValueError(f"Unknown source layer for {revision}")
            if sha256(raw).hexdigest() != checksum:
                raise ValueError(f"Bulk revision changed: {revision}")
            _, nodes, texts = independent(raw, extra_kinds={"Sentence"})
            xml = ET.fromstring(raw)
            law = xml if xml.tag == "Law" else xml.find(".//Law")
            if law is None:
                raise ValueError(f"Missing Law element in {revision}")
            sources[revision] = {"source": source, "locator": locator, "sha256": checksum}
            for header_path, heading in headings:
                table, separator, suffix = header_path.rpartition("/TableRow[")
                if not separator:
                    raise ValueError(f"No table path for {header_path}")
                match = CELL.fullmatch(separator + suffix)
                if not match or texts[header_path] != heading:
                    raise ValueError(f"Indexed and raw heading differ at {header_path}")
                column = int(match[2])
                cells = defaultdict(lambda: defaultdict(list))
                raw_table = law.find("./" + table.removeprefix("/Law[1]/"))
                if raw_table is None or raw_table.tag != "Table":
                    raise ValueError(f"Independent table location differs at {table}")
                merged = any(cell.get(key, "1") != "1" for cell in raw_table.iter("TableColumn")
                             for key in ("rowspan", "colspan"))
                deeper = False
                for path, text in texts.items():
                    if not path.startswith(table + "/"):
                        continue
                    coordinate = CELL.fullmatch(path.removeprefix(table))
                    if coordinate and not any(nodes[path][2:]):
                        cells[int(coordinate[1])][int(coordinate[2])].append({"path": path, "text": text})
                    else:
                        deeper = True
                result = {"revision": revision, "heading_path": header_path, "heading": heading,
                          "merged_cells": merged, "contains_nested_or_inactive_sentences": deeper}
                articles = [n[1] for path, n in nodes.items() if n[0] == "Article" and table.startswith(path + "/")]
                if articles:
                    result["containing_article_number"] = articles[-1]
                results.append({**result, **classify(cells, column, complex_layout=merged or deeper)})
    return {"asof": meta["asof"], "bulk_sha256": meta["bulk_sha256"], "revisions_screened": total_revisions,
            "sentences_in_index": total_sentences, "headings_screened": list(HEADINGS),
            "source_revisions": sources, "column_statuses": dict(Counter(row["status"] for row in results)),
            "columns_in_tables_with_merged_cells": sum(row["merged_cells"] for row in results),
            "columns_in_tables_with_nested_or_inactive_sentences": sum(
                row["contains_nested_or_inactive_sentences"] for row in results),
            "gap_candidates": sum(len(row.get("gap_candidates", ())) for row in results),
            "overlap_candidates": sum(len(row.get("overlap_candidates", ())) for row in results),
            "columns": results,
            "limitations": ["exact observed headings in ordinary TableRow first-row cells and one same-column placement output",
                            "candidates describe adjacent range boundaries, not failures of legal applicability",
                            "complex grids, unrecognized headings and out-of-range coverage are unassessed"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = run(args.data, args.db)
    raw = json_bytes(result)
    if args.verify:
        if args.report.read_bytes() != raw:
            raise ValueError("The complete temperature heading scan differs")
    else:
        write_atomic(args.report, raw)
    print(result["column_statuses"], result["gap_candidates"], "gaps", result["overlap_candidates"], "overlaps")


if __name__ == "__main__":
    main()
