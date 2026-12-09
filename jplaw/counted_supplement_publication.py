"""Compare a published amendment with its distinct e-Gov supplement extracts."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from zipfile import ZipFile

from .audit import independent
from .counted_reference_index import source_bytes
from .counted_supplement import STATUS, supplement_attributes
from .enactments import house_document
from .source import json_bytes, write_atomic


HOUSE_URL = "https://www.shugiin.go.jp/internet/itdb_housei.nsf/html/housei/19320170524036.htm"
HOUSE_SHA256 = "0e52945d42e9ea2a4d31dda138e58c80b50977dbe4bcaa923cf247715c136564"
AMENDMENT = "平成二九年五月二四日法律第三六号"


def published_article(root, *, offline):
    document, source = house_document(root, HOUSE_URL, offline=offline, expected=HOUSE_SHA256, expanded_layout=True)
    first, second, fourth = [document.at(anchor) for anchor in ("DA00087", "DA00088", "DA00091")]
    paragraphs = []
    for position, prefix in zip((first, second, fourth - 1, fourth), ("第四条", "２", "３", "４"), strict=True):
        anchor, text = document.paragraphs[position]
        printed, _, body = text.partition("　")
        if prefix != printed or not body:
            raise ValueError("House Article 4 paragraph heading disagrees with its anchored scope")
        paragraphs.append({"number": len(paragraphs) + 1, "anchor": anchor, "position": position, "text": body})
    if not first < second < fourth - 1 < fourth:
        raise ValueError("House Article 4 paragraphs are not ordered")
    if "前三項の場合において、前条の規定は、適用しない。" != paragraphs[-1]["text"]:
        raise ValueError("The promulgated relative reference text differs")
    return source, paragraphs


def project(raw, checksum, ref, original):
    scope, path = ref["target_scope"], ref["path"]
    _, nodes, sentences = independent(raw, extra_kinds={"Sentence"})
    attrs = supplement_attributes(raw, ref["revision"])[scope]
    if attrs["amend_law_num"] != AMENDMENT or attrs["extract"] != "true":
        raise ValueError("Expected a dated extract of the original amending law")
    article, _, _ = ref["owner"].rpartition("/Paragraph[")
    if not article.startswith(scope + "/") or nodes[article] != ("Article", "4", 0, 0, 0):
        raise ValueError("The extract does not retain supplementary Article 4")
    direct_paragraph = re.compile(re.escape(article) + r"/Paragraph\[(\d+)\]")
    original_by_num = {row["number"]: row["text"] for row in original}
    visible = []
    ordered = sorted((int(match[1]), node_path, meta) for node_path, meta in nodes.items()
                     if (match := direct_paragraph.fullmatch(node_path)) and meta[0] == "Paragraph")
    for _, node_path, (_, printed, *flags) in ordered:
        if any(flags):
            raise ValueError(f"Inactive paragraph requires separate review at {node_path}")
        number = int(printed)
        direct_text = re.compile(re.escape(node_path) + r"/ParagraphSentence\[\d+\]/Sentence\[\d+\]")
        body = "".join(text for sentence_path, text in sentences.items() if direct_text.fullmatch(sentence_path))
        if body != original_by_num[number]:
            raise ValueError(f"Extract paragraph introductory text differs from publication at {node_path}")
        visible.append({"number": number, "path": node_path, "text": body})
    start, stop = ref["span"]
    numbers = [row["number"] for row in visible]
    if (checksum != ref["source_sha256"] or any(nodes[path][2:]) or sentences[path][start:stop] != ref["quote"]
            or ref["quote"] != "前三項" or not visible or numbers != sorted(set(numbers))
            or visible[-1]["number"] != 4 or visible[-1]["path"] != ref["owner"]):
        raise ValueError("The indexed quotation differs from the matching paragraph")
    missing = sorted(original_by_num.keys() - set(numbers))
    if not missing or any(number >= 4 for number in missing):
        raise ValueError("The visible projection does not omit a preceding paragraph")
    return {"reference": ref, "supplement": attrs, "visible_paragraphs": visible,
            "omitted_preceding_paragraph_numbers": missing,
            "status": "extract-omits-original-targets", "legal_applicability": "unverified"}


def matching_references(receipt, census):
    fingerprint, count = sha256(), 0
    selected = []
    for line in receipt:
        fingerprint.update(line)
        count += 1
        row = json.loads(line)
        if row["supplement"]["amend_law_num"] != AMENDMENT:
            continue
        if row["status"] != STATUS or row["quote"] != "前三項" or row["supplement"]["extract"] != "true":
            raise ValueError("The amendment cohort contains an unreviewed source formula")
        selected.append({key: row[key] for key in (
            "revision", "path", "owner", "source_sha256", "span", "quote", "target_scope", "status")})
    if fingerprint.hexdigest() != census["output_receipt_sha256"] or count != census["references"] or not selected:
        raise ValueError("The audit receipt differs from the pinned supplement census")
    return selected


def evaluate(root, db, report, receipt, *, offline):
    census = json.loads(report)
    references = matching_references(receipt, census)
    source, original = published_article(root, offline=offline)
    projections = []
    with ZipFile(root / "bulk.zip") as archive:
        for ref in references:
            revision = ref["revision"]
            raw, checksum = source_bytes(root, archive, db, revision)
            law, date, title, distribution, locator = db.execute(
                "SELECT law,label_date,title,source,locator FROM revision WHERE id=?", (revision,)
            ).fetchone()
            evidence = project(raw, checksum, ref, original)
            evidence["source"] = {"law": law, "edition_label_date": date, "title": title,
                                  "distribution": distribution, "locator": locator, "sha256": checksum,
                                  "url": f"https://laws.e-gov.go.jp/law/{law}/{revision.split('_', 1)[1]}"}
            projections.append(evidence)
    return {"supplement_report_sha256": sha256(report).hexdigest(),
            "supplement_receipt_sha256": census["output_receipt_sha256"],
            "index_report_sha256": census["index_report_sha256"], "publication": source, "amendment": AMENDMENT,
            "promulgated_paragraphs": original, "projections": projections,
            "limitations": ["This compares paragraph openings and the relative-reference wording.",
                            "Tables, triggering conditions, transitional applicability and legal effect remain unverified."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("data/law.db"))
    parser.add_argument("--supplement-report", type=Path, default=Path("evidence/counted-supplement.json"))
    parser.add_argument("--supplement-rows", type=Path, default=Path("data/counted-supplement.jsonl"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if len({path.resolve() for path in (args.db, args.supplement_report, args.supplement_rows, args.output)}) != 4:
        parser.error("The database and the report, receipt and output files require distinct paths")
    with (args.supplement_rows.open("rb") as receipt,
          sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as db):
        evidence = evaluate(args.data, db, args.supplement_report.read_bytes(), receipt, offline=args.offline)
    output = json_bytes(evidence)
    if args.verify:
        if args.output.read_bytes() != output:
            raise ValueError("Publication comparisons differ from retained evidence")
    else:
        write_atomic(args.output, output)
    print(len(evidence["projections"]), "e-Gov extracts omit printed preceding paragraphs", flush=True)


if __name__ == "__main__":
    main()
