"""Replay nested, differently encoded, and tariff appendix addresses from official XML."""
import argparse
import json
from pathlib import Path
import re
import sqlite3
from zipfile import ZipFile

from .cite import NUM, number
from .counted_reference_index import source_bytes
from .numbered_appendix import Address, ROOT, SUBTABLE_NUMBER, label_address, source_projection
from .source import digest, json_bytes, write_atomic


CASES = {
    "immigration-medical-stay": (
        "215M10000008036_20261028_508M60000100151",
        ROOT + "MainProvision[1]/Chapter[3]/Section[2]/Article[6]/Paragraph[1]/Item[1]/ItemSentence[1]/Sentence[1]",
        "別表第一の五", 75, 81,
    ),
    "witness-accommodation": (
        "323M40000800008_20260701_508M60000800060",
        ROOT + "MainProvision[1]/Chapter[6]/Article[7]/Paragraph[1]/ParagraphSentence[1]/Sentence[1]",
        "別表第二の一", 86, 92,
    ),
    "tariff-chapter": (
        "335AC0000000036_20260401_508AC0000000005",
        ROOT + "MainProvision[1]/Article[15]/Paragraph[1]/Item[2]/ItemSentence[1]/Column[1]/Sentence[1]",
        "別表第二十五", 5, 11,
    ),
    "passport-photograph-table": (
        "332M50000100045_20260917_508M60001800001",
        ROOT + "MainProvision[1]/Chapter[1]/Section[2]/Article[16]/Paragraph[1]/Item[2]/ItemSentence[1]/Sentence[1]",
        "別表第一", 23, 27,
    ),
}
TARIFF_CHAPTER = re.compile(rf"^第({NUM})類\s")
TARIFF_TABLE = ROOT + "AppdxTable[1]"
TARIFF_LAW = "143AC0000000054"


def record(db, archive, root, revision):
    raw, checksum = source_bytes(root, archive, db, revision)
    url = f"https://laws.e-gov.go.jp/law/{revision[:15]}/{revision[16:]}"
    return {"revision": revision, "sha256": checksum, "url": url}, source_projection(raw)


def review(root, db, report, rows):
    baseline = json.loads(report.read_bytes())
    if digest(rows) != baseline["receipt_sha256"]:
        raise ValueError("Appendix source review requires the complete verified receipt")
    requested = {locator: name for name, locator in CASES.items()}
    selected = {}
    with rows.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            locator = (row["revision"], row["path"], row["quote"], *row["span"])
            if name := requested.get(locator):
                if name in selected:
                    raise ValueError(f"Nonunique source occurrence for {name}")
                selected[name] = row
    if selected.keys() != CASES.keys():
        raise ValueError("Missing reviewed appendix reference")
    output = {}
    with ZipFile(root / "bulk.zip") as archive:
        for name, row in selected.items():
            source, (_, sentences, _) = record(db, archive, root, row["revision"])
            text = sentences[row["path"]]
            start, stop = row["span"]
            if text[start:stop] != row["quote"] or source["sha256"] != row["source_sha256"]:
                raise ValueError(f"Source text differs for {name}")
            if name == "tariff-chapter":
                revision, = db.execute("SELECT revision FROM inventory WHERE law=?", (TARIFF_LAW,)).fetchone()
                target, (titles, body, _) = record(db, archive, root, revision)
                chapter, = [(path, sentence) for path, sentence in body.items()
                            if path.startswith(TARIFF_TABLE + "/") and (heading := TARIFF_CHAPTER.match(sentence))
                            and number(heading[1]) == "25"]
                if (row["status"] != "table-row-or-tariff-address-unverified" or titles[TARIFF_TABLE][2] != "別表"
                        or text[start - len("関税定率法"):stop + 1] != "関税定率法別表第二十五類"):
                    raise ValueError("The reviewed tariff citation no longer crosses a table and chapter boundary")
                output[name] = {"grade": "raw-xml-namespace-distinction", "source": source, "reference": row,
                                "source_text": text, "target": target, "target_table": TARIFF_TABLE,
                                "target_table_title": titles[TARIFF_TABLE][2], "chapter_path": chapter[0],
                                "chapter_caption": chapter[1]}
            elif name == "passport-photograph-table":
                target, (titles, _, _) = record(db, archive, root, row["target_revision"])
                (path, (kind, _, printed, *flags)), = [(path, values) for path, values in titles.items()
                                                       if values[2] == row["quote"] and not any(values[3:])]
                if (row["status"] != "displayed-appendix-present" or kind != "AppdxStyle" or any(flags)
                        or row["target_paths"] != [path] or target["sha256"] != row["target_sha256"]):
                    raise ValueError("The reviewed table title no longer uses the AppdxStyle XML element")
                output[name] = {"grade": "raw-xml-title-and-element-type-disagreement", "source": source,
                                "reference": row, "source_text": text, "target": target, "target_table": path,
                                "target_table_title": printed, "target_element_kind": kind}
            else:
                target, (titles, _, subtables) = record(db, archive, root, row["target_revision"])
                path, = row["target_paths"]
                parent = path.rsplit("/", 1)[0]
                title, *flags = subtables[parent][path]
                table_title = titles[parent][2]
                number_label = SUBTABLE_NUMBER.match(title)
                if (row["status"] != "displayed-nested-table-present" or target["sha256"] != row["target_sha256"]
                        or any(flags) or label_address(table_title, "table") != Address("table", tuple(row["number"][:-1]))
                        or number_label is None or number(number_label[1]) != row["number"][-1]):
                    raise ValueError(f"The numbered nested table differs for {name}")
                output[name] = {"grade": "raw-xml-numbered-nested-table", "source": source, "reference": row,
                                "source_text": text, "target": target, "target_table": parent,
                                "target_table_title": table_title, "nested_table_title": title}
    return {"index_report_sha256": digest(report), "receipt_sha256": baseline["receipt_sha256"], "cases": output,
            "scope": "Observed source spans, XML labels and structural relationships. Legal applicability is unverified."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--rows", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db:
        result = json_bytes(review(args.data, db, args.report, args.rows))
    if args.verify:
        if args.output.read_bytes() != result:
            raise ValueError("Numbered appendix source review changed")
    else:
        write_atomic(args.output, result)
    print("Replayed four numbered appendix and tariff source observations", flush=True)


if __name__ == "__main__":
    main()
